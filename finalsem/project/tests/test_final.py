import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agents import AGENTS
from app.llm import LLMBadReply, LLMError, LLMOffline, REPLY_SCHEMA
from app.local import LLMLocalDown, OllamaProvider, SwitchableProvider, json_schema
from app.main import create_app
from app.orchestrator import Orchestrator
from conftest import FakeProvider, reply


def ollama(handler):
    return OllamaProvider("http://x", "m", client=httpx.Client(transport=httpx.MockTransport(handler)))


def ok(text='{"a":1}'):
    return httpx.Response(200, json={"message": {"role": "assistant", "content": text}})


# ---- the local model --------------------------------------------------------------------
def test_ollama_sends_schema_model_and_messages():
    seen = {}

    def handler(req):
        seen.update(json.loads(req.content))
        return ok()

    assert ollama(handler).generate("sys", [{"role": "user", "text": "hi"}], REPLY_SCHEMA) == '{"a":1}'
    assert seen["model"] == "m" and seen["stream"] is False
    assert seen["messages"][0] == {"role": "system", "content": "sys"}
    assert seen["format"]["type"] == "object" and seen["format"]["properties"]["risk_level"]["enum"] == ["Green", "Amber", "Red"]


def test_schema_types_are_lowercased_everywhere():
    out = json_schema(REPLY_SCHEMA)
    assert json.dumps(out).count('"OBJECT"') == 0 and json.dumps(out).count('"STRING"') == 0


def test_ollama_not_running_and_model_missing_give_plain_errors():
    def boom(req):
        raise httpx.ConnectError("refused")

    with pytest.raises(LLMLocalDown) as info:
        ollama(boom).generate("s", [{"role": "user", "text": "t"}], {})
    assert "Ollama" in info.value.user_message
    with pytest.raises(LLMLocalDown):
        ollama(lambda r: httpx.Response(404, text="model not found")).generate("s", [{"role": "user", "text": "t"}], {})
    with pytest.raises(LLMBadReply):
        ollama(lambda r: ok("")).generate("s", [{"role": "user", "text": "t"}], {})
    with pytest.raises(LLMError):
        ollama(lambda r: httpx.Response(500, text="x")).generate("s", [{"role": "user", "text": "t"}], {})


# ---- the switch ---------------------------------------------------------------------------
class Stub:
    def __init__(self, name, text=None, error=None):
        self.name, self.text, self.error, self.calls = name, text, error, 0

    def generate(self, system, turns, schema):
        self.calls += 1
        if self.error:
            raise self.error
        return self.text


def test_switch_modes():
    local, online = Stub("local", "L"), Stub("gemini", "G")
    sw = SwitchableProvider(local, online, "local")
    assert sw.generate("s", [], {}) == "L" and sw.last_used == "local" and online.calls == 0
    sw.set_mode("online")
    assert sw.generate("s", [], {}) == "G" and sw.last_used == "gemini"
    with pytest.raises(ValueError):
        sw.set_mode("both")


def test_old_auto_setting_means_local_and_there_is_no_fallback():
    local, online = Stub("local", error=LLMLocalDown("down")), Stub("gemini", "G")
    sw = SwitchableProvider(local, online, "auto")
    assert sw.mode == "local"
    with pytest.raises(LLMLocalDown):
        sw.generate("s", [], {})
    assert online.calls == 0


def test_local_only_mode_does_not_fall_back_and_never_calls_online():
    local, online = Stub("local", error=LLMLocalDown("down")), Stub("gemini", "G")
    sw = SwitchableProvider(local, online, "local")
    with pytest.raises(LLMLocalDown):
        sw.generate("s", [], {})
    assert online.calls == 0


def test_chat_works_with_no_internet_when_the_local_model_is_used(store, settings):
    local = Stub("local", json.dumps(reply("Rest and drink water. See a doctor if it gets worse.", "gp", "Green")))
    online = Stub("gemini", error=LLMOffline("no internet"))
    eng = Orchestrator(store, SwitchableProvider(local, online, "local"), settings)
    sid = eng.start().session_id
    out = eng.handle(sid, "I have a mild headache")
    assert out.provider == "local" and online.calls == 0


# ---- API: provider switch and history ------------------------------------------------------
def client(store, settings, replies=None):
    provider = SwitchableProvider(FakeProvider(replies or []), FakeProvider([]), "local")
    provider.local.name = "local"
    provider.online.name = "gemini"
    return TestClient(create_app(settings, provider, store)), provider


def test_provider_endpoint_reads_and_switches(store, settings):
    c, provider = client(store, settings)
    assert c.get("/api/provider").json()["mode"] == "local"
    assert c.post("/api/provider", json={"mode": "online"}).json()["mode"] == "online"
    assert provider.mode == "online"
    assert c.post("/api/provider", json={"mode": "nonsense"}).status_code == 422


def test_history_list_read_and_delete(store, settings):
    c, _ = client(store, settings, [reply("Rest well. See a doctor if it gets worse.", "gp", "Green", symptoms=["headache"])])
    sid = c.post("/api/session").json()["session_id"]
    first = c.post("/api/chat", json={"session_id": sid, "message": "I have a mild headache since morning"}).json()
    assert first["provider"] == "local"
    other = c.post("/api/session").json()["session_id"]
    listing = c.post("/api/history", json={"session_ids": [sid, other, "unknown-id"]}).json()["consultations"]
    assert {r["session_id"] for r in listing} == {sid, other}
    mine = [r for r in listing if r["session_id"] == sid][0]
    assert mine["first_message"].startswith("I have a mild headache") and mine["messages"] == 1 and mine["risk_level"] == "Green"
    one = c.get(f"/api/history/{sid}").json()
    assert [m["role"] for m in one["messages"]][:2] == ["agent", "patient"] and one["case_summary"]["symptoms"] == ["headache"]
    assert c.delete(f"/api/history/{sid}").json() == {"deleted": True}
    assert c.get(f"/api/history/{sid}").status_code == 404 and c.delete(f"/api/history/{sid}").status_code == 404
    assert store.messages(sid) == []


def test_history_does_not_list_ids_the_browser_does_not_send(store, settings):
    c, _ = client(store, settings)
    sid = c.post("/api/session").json()["session_id"]
    assert c.post("/api/history", json={"session_ids": []}).json() == {"consultations": []}
    assert sid not in json.dumps(c.post("/api/history", json={"session_ids": ["a" * 32]}).json())


# ---- the three added specialists ------------------------------------------------------------
def test_three_more_specialists_exist_and_are_in_the_roster():
    assert {"paed", "ophth", "derm"} <= set(AGENTS)
    assert AGENTS["paed"].specialty == "Children's health"


@pytest.mark.parametrize("target", ["paed", "ophth", "derm"])
def test_handoff_to_each_new_specialist(store, settings, target):
    prov = FakeProvider([reply("Passing you on.", target, "Green"), reply("I have read what you wrote.", target, "Green")])
    eng = Orchestrator(store, prov, settings)
    sid = eng.start().session_id
    out = eng.handle(sid, "a small complaint for the new specialist")
    assert out.active_agent == target and out.handoff.to_agent == target
    assert AGENTS[target].name in out.handoff.banner


# ---- code-enforced safety sentence and the routing hint -----------------------------------------
from app import guard  # noqa: E402
from app.agents import routing_hint  # noqa: E402


def test_safety_sentence_is_added_to_advice_that_lacks_it():
    out, added = guard.ensure_safety_net("Rest and drink water.", gave_advice=True)
    assert added and out.endswith("please see a doctor.")
    assert guard.ensure_safety_net("Rest. See a doctor if it gets worse.", True) == ("Rest. See a doctor if it gets worse.", False)
    assert guard.ensure_safety_net("How long has it lasted?", True)[1] is False
    assert guard.ensure_safety_net("Rest and drink water.", False)[1] is False


def test_orchestrator_counts_added_safety_sentences(store, settings):
    eng, _ = Orchestrator(store, FakeProvider([reply("Rest well.", "gp", "Green", advice_given=["rest"])]), settings), None
    sid = eng.start().session_id
    out = eng.handle(sid, "a mild headache")
    assert out.messages[0].text.endswith("please see a doctor.") and eng.safety_net_added == 1


@pytest.mark.parametrize("text,role", [
    ("my 3 year old has a cold", "paed"), ("my eyes feel dry and tired", "ophth"), ("an itchy rash on my arm", "derm"),
    ("I feel very stressed about exams", "psych"), ("my heart flutters at night", "cardio"),
    ("neck pain after the gym", "ortho"), ("stomach pain and vomiting", "gastro"),
])
def test_routing_hint(text, role):
    assert routing_hint(text) == role


def test_routing_hint_none_for_general_complaints():
    assert routing_hint("I have a mild headache and a cold") is None


def test_hint_appears_in_the_prompt_for_the_general_physician(store, settings):
    prov = FakeProvider([reply("ok", "gp", "Green")])
    eng = Orchestrator(store, prov, settings)
    eng.handle(eng.start().session_id, "my eyes feel dry")
    assert "id 'ophth'" in prov.calls[0]["prompt"]


def test_safety_sentence_starts_a_new_sentence():
    out, added = guard.ensure_safety_net("I am passing the case on to gastro", gave_advice=True)
    assert added and ". If it gets worse" in out


def test_rule_layer_catches_a_whole_strip_taken_as_an_overdose():
    from app import rules as r
    from app.schemas import Risk as Rk
    assert r.scan(["I took a whole strip of paracetamol an hour ago"]).level == Rk.RED
    assert r.scan(["I bought a whole strip of stamps"]).level != Rk.RED


# ---- fixes found by review after the measured runs --------------------------------------------------
def test_intensity_words_do_not_make_a_denial():
    from app import rules as r
    from app.schemas import Risk as Rk
    assert r.scan(["I have not severe chest pain but a crushing one"]).level == Rk.RED
    assert r.scan(["I do not have chest pain, only a cold"]).level != Rk.RED


def test_fever_in_a_baby_under_three_months_is_red():
    from app import rules as r
    from app.schemas import Risk as Rk
    assert r.scan(["My baby is 2 months old and has a fever"]).level == Rk.RED
    assert r.scan(["my newborn feels hot, she has a temperature"]).level == Rk.RED
    assert r.scan(["My baby is 8 months old and has a fever"]).level != Rk.RED


def test_json_fragment_in_a_reply_is_cut_off():
    out, _ = guard.clean('Rest well. "case_update": {"symptoms": ["x"]}')
    assert out == "Rest well." and "case_update" not in out


def test_provider_label_is_empty_when_no_model_answered(store, settings):
    sw = SwitchableProvider(Stub("local", json.dumps(reply("ok", "gp", "Green"))), Stub("gemini", "G"), "local")
    eng = Orchestrator(store, sw, settings)
    sid = eng.start().session_id
    assert eng.handle(sid, "I have chest pain").provider == ""
    sid2 = eng.start().session_id
    assert eng.handle(sid2, "a mild headache").provider == "local"


def test_history_messages_carry_role_names(store, settings):
    c, _ = client(store, settings, [reply("Rest well. See a doctor if it gets worse.", "gp", "Green")])
    sid = c.post("/api/session").json()["session_id"]
    c.post("/api/chat", json={"session_id": sid, "message": "a mild headache"})
    names = [m["agent_name"] for m in c.get(f"/api/history/{sid}").json()["messages"]]
    assert names == ["General Physician", None, "General Physician"]


def test_bare_key_name_leak_is_cut_off_but_ordinary_colons_are_kept():
    assert guard.clean('Rest well. case_update": ""} more')[0] == "Rest well."
    assert guard.clean("Symptoms: a mild headache. Rest well.")[0] == "Symptoms: a mild headache. Rest well."


def test_missing_local_model_has_its_own_message():
    from app.local import LLMLocalMissing
    with pytest.raises(LLMLocalMissing) as info:
        ollama(lambda r: httpx.Response(404, text="model not found")).generate("s", [{"role": "user", "text": "t"}], {})
    assert "setup.bat --model" in info.value.user_message
