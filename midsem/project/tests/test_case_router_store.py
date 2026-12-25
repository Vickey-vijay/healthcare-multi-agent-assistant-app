import pytest

from app.agents import AGENTS
from app.llm import LLMBadReply, parse_json_reply
from app.router import decide_next
from app.schemas import CaseSummary, CaseUpdate, Risk

PERSONAL = {"name", "phone", "email", "address", "ip", "ip_address", "user_agent", "mobile", "username", "login"}


def test_case_merge_keeps_old_and_adds_new_without_duplicates():
    case = CaseSummary()
    case.merge(CaseUpdate(symptoms=["stomach pain"], duration_severity="3 days, moderate",
                          answers_given=["no fever"], advice_given=["drink water"]), "gp")
    case.merge(CaseUpdate(symptoms=["Stomach pain", "nausea"], answers_given=["No fever"],
                          advice_given=["avoid spicy food"]), "gastro")
    assert case.symptoms == ["stomach pain", "nausea"]
    assert case.answers_given == ["no fever"]
    assert case.duration_severity == "3 days, moderate"
    assert case.agent_trail == ["gp", "gastro"]
    assert any(a.startswith("gastro:") for a in case.advice_given)


def test_risk_parse_defaults_to_green():
    assert Risk.parse("amber") == Risk.AMBER
    assert Risk.parse("nonsense") == Risk.GREEN
    assert Risk.parse(None) == Risk.GREEN


def test_router_accepts_valid_switch_and_rejects_unknown():
    assert decide_next("gp", "gastro", ["gp"], AGENTS) == "gastro"
    assert decide_next("gp", "dermatologist", ["gp"], AGENTS) == "gp"
    assert decide_next("gp", "gp", ["gp"], AGENTS) == "gp"
    assert decide_next("gp", "GASTRO ", ["gp"], AGENTS) == "gastro"


def test_router_blocks_ping_pong():
    assert decide_next("gastro", "gp", ["gp", "gastro"], AGENTS) == "gastro"


def test_store_holds_no_identifying_columns(store):
    names = {c.lower() for c in store.column_names()}
    assert not (names & PERSONAL), names & PERSONAL


def test_store_session_roundtrip(store):
    sid = store.create_session()
    assert len(sid) == 32
    store.add_message(sid, "patient", "hello")
    store.add_message(sid, "agent", "hi", "gp", "Green")
    state = store.get_session(sid)
    assert state["active_agent"] == "gp" and state["risk_level"] == "Green"
    assert [m["role"] for m in store.messages(sid)] == ["patient", "agent"]
    assert store.get_session("missing") is None


def test_parse_json_reply_variants():
    assert parse_json_reply('{"a": 1}') == {"a": 1}
    assert parse_json_reply('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_reply('Sure! {"a": 1} done') == {"a": 1}
    with pytest.raises(LLMBadReply):
        parse_json_reply("not json at all")
