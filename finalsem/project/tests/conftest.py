import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings  # noqa: E402
from app.store import Store  # noqa: E402


class FakeProvider:
    """A scripted stand-in for Gemini. Each call pops the next reply (a dict or a raw string)."""
    name = "fake"

    def __init__(self, replies=None, error=None):
        self.replies = list(replies or [])
        self.error = error
        self.calls = []

    def generate(self, system, turns, schema):
        self.calls.append({"system": system, "prompt": turns[-1]["text"]})
        if self.error:
            raise self.error
        item = self.replies.pop(0)
        return item if isinstance(item, str) else json.dumps(item)


def reply(text="Okay.", nxt="gp", risk="Green", **update):
    return {"reply": text, "next_agent": nxt, "risk_level": risk,
            "case_update": {"symptoms": [], "duration_severity": "", "answers_given": [], "advice_given": [], **update}}


@pytest.fixture
def settings(tmp_path):
    return Settings(gemini_api_key="test-key", gemini_model="test-model", db_path=tmp_path / "t.db",
                    log_path=tmp_path / "t.log", max_history_turns=12, max_message_chars=300,
                    llm_retries=3, llm_timeout_s=5, llm_min_interval_s=0, provider_mode="local", ollama_url="http://localhost:11434",
                    ollama_model="test", ollama_timeout_s=5, ollama_num_ctx=2048, emergency_number="112", crisis_line="Tele-MANAS 14416")


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "s.db")
