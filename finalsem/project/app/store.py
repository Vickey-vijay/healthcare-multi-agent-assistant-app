"""SQLite storage. Sessions are identified only by a random ID: no name, phone, email,
address, IP address or browser details are stored anywhere."""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterator, List, Optional

from .schemas import CaseSummary

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    session_id   TEXT PRIMARY KEY,
    created_at   TEXT NOT NULL,
    active_agent TEXT NOT NULL,
    risk_level   TEXT NOT NULL,
    escalated    INTEGER NOT NULL DEFAULT 0,
    case_json    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    created_at TEXT NOT NULL,
    role       TEXT NOT NULL,
    agent_id   TEXT,
    text       TEXT NOT NULL,
    risk_level TEXT
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, id);
"""


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False) if str(path) == ":memory:" else None
        with self._conn() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = self._memory_conn or sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            if self._memory_conn is None:
                conn.close()

    def create_session(self, first_agent: str = "gp") -> str:
        session_id = uuid.uuid4().hex
        case = CaseSummary(agent_trail=[first_agent])
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO sessions(session_id, created_at, active_agent, risk_level, escalated, case_json)"
                " VALUES (?,?,?,?,0,?)",
                (session_id, _now(), first_agent, "Green", case.model_dump_json()),
            )
        return session_id

    def get_session(self, session_id: str) -> Optional[Dict]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE session_id=?", (session_id,)).fetchone()
        if row is None:
            return None
        return {
            "session_id": row["session_id"],
            "active_agent": row["active_agent"],
            "risk_level": row["risk_level"],
            "escalated": bool(row["escalated"]),
            "case": CaseSummary.model_validate(json.loads(row["case_json"])),
        }

    def save_state(self, session_id: str, active_agent: str, risk_level: str,
                   escalated: bool, case: CaseSummary) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE sessions SET active_agent=?, risk_level=?, escalated=?, case_json=? WHERE session_id=?",
                (active_agent, risk_level, int(escalated), case.model_dump_json(), session_id),
            )

    def add_message(self, session_id: str, role: str, text: str,
                    agent_id: Optional[str] = None, risk_level: Optional[str] = None) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO messages(session_id, created_at, role, agent_id, text, risk_level)"
                " VALUES (?,?,?,?,?,?)",
                (session_id, _now(), role, agent_id, text, risk_level),
            )

    def messages(self, session_id: str) -> List[Dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT role, agent_id, text, risk_level FROM messages WHERE session_id=? ORDER BY id",
                (session_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def summaries(self, session_ids: List[str]) -> List[Dict]:
        """One short line per consultation, newest first, for the history screen."""
        out: List[Dict] = []
        for sid in session_ids:
            state = self.get_session(sid)
            if state is None:
                continue
            msgs = self.messages(sid)
            first = next((m["text"] for m in msgs if m["role"] == "patient"), "")
            with self._conn() as conn:
                created = conn.execute("SELECT created_at FROM sessions WHERE session_id=?", (sid,)).fetchone()["created_at"]
            out.append({"session_id": sid, "created_at": created, "risk_level": state["risk_level"],
                        "escalated": state["escalated"], "agents": state["case"].agent_trail,
                        "first_message": first[:90], "messages": sum(1 for m in msgs if m["role"] == "patient")})
        return sorted(out, key=lambda x: x["created_at"], reverse=True)

    def delete_session(self, session_id: str) -> bool:
        """Remove a consultation and everything saved under its ID."""
        with self._conn() as conn:
            conn.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
            cur = conn.execute("DELETE FROM sessions WHERE session_id=?", (session_id,))
            return cur.rowcount > 0

    def column_names(self) -> List[str]:
        """Every column in every table; used by a test that checks nothing identifies a person."""
        names: List[str] = []
        with self._conn() as conn:
            for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                if table.startswith("sqlite_"):
                    continue
                names += [r["name"] for r in conn.execute(f"PRAGMA table_info({table})")]
        return names


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
