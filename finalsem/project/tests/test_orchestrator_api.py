import httpx
import pytest
from fastapi.testclient import TestClient

from app.llm import GeminiProvider, LLMBadReply, LLMKeyError, LLMRateLimit
from app.main import create_app
from app.orchestrator import BadMessage, Orchestrator, SessionNotFound
from conftest import FakeProvider, reply


def make(store, settings, replies=None, error=None):
    provider = FakeProvider(replies, error)
    return Orchestrator(store, provider, settings), provider


def test_green_case_stays_with_gp_and_updates_summary(store, settings):
    eng, _ = make(store, settings, [reply("Likely a strain. Rest and use a warm compress.", "gp", "Green",
                                          symptoms=["neck pain"], advice_given=["rest"])])
    sid = eng.start().session_id
    out = eng.handle(sid, "neck pain after my first gym session")
    assert out.risk_level == "Green" and out.active_agent == "gp" and out.handoff is None
    assert out.case_summary.symptoms == ["neck pain"]


def test_handoff_shows_banner_and_new_agent_opens_with_summary(store, settings):
    eng, provider = make(store, settings, [
        reply("This sounds like a stomach issue.", "gastro", "Green", symptoms=["stomach pain"],
              duration_severity="2 weeks, mild", answers_given=["no vomiting"]),
        reply("I have read that you have had stomach pain for two weeks. Is it worse after meals?", "gastro", "Green"),
    ])
    sid = eng.start().session_id
    out = eng.handle(sid, "stomach pain, mild, for two weeks, no vomiting")
    assert out.handoff.to_agent == "gastro"
    assert out.handoff.banner == "Shifting you to the Gastroenterologist, who will take care of you from here."
    assert out.active_agent == "gastro" and len(out.messages) == 2
    second_prompt = provider.calls[1]["prompt"]
    assert "stomach pain" in second_prompt and "no vomiting" in second_prompt
    assert "taken over" in second_prompt
    assert out.case_summary.agent_trail == ["gp", "gastro"]


def test_rule_layer_red_stops_flow_without_calling_model(store, settings):
    eng, provider = make(store, settings, [])
    sid = eng.start().session_id
    out = eng.handle(sid, "I have chest pain and sweating")
    assert out.escalated and out.risk_level == "Red"
    assert "hospital" in out.urgent_message and "112" in out.urgent_message
    assert provider.calls == []
    again = eng.handle(sid, "hello?")
    assert again.escalated and provider.calls == []


def test_model_cannot_lower_a_rule_amber(store, settings):
    eng, _ = make(store, settings, [reply("Rest and fluids.", "gp", "Green", symptoms=["fever"])])
    sid = eng.start().session_id
    out = eng.handle(sid, "I have had fever for 5 days")
    assert out.risk_level == "Amber"


def test_model_red_escalates_even_when_rules_miss_it(store, settings):
    eng, _ = make(store, settings, [reply("Please seek help.", "gp", "Red")])
    sid = eng.start().session_id
    out = eng.handle(sid, "I feel strange and odd all of a sudden")
    assert out.escalated and out.risk_level == "Red"


def test_self_harm_gets_crisis_message(store, settings):
    eng, _ = make(store, settings, [])
    sid = eng.start().session_id
    out = eng.handle(sid, "I want to end my life")
    assert out.escalated and "Tele-MANAS" in out.urgent_message and "safety" in out.urgent_message


def test_unknown_next_agent_is_ignored(store, settings):
    eng, _ = make(store, settings, [reply("Okay", "dermatologist", "Green")])
    sid = eng.start().session_id
    assert eng.handle(sid, "a small rash on my arm").active_agent == "gp"


def test_bad_json_is_retried_once_then_fails_cleanly(store, settings):
    eng, provider = make(store, settings, ["oops", reply("fine", "gp", "Green")])
    sid = eng.start().session_id
    assert eng.handle(sid, "I have a headache").messages[0].text == "fine"
    assert len(provider.calls) == 2
    eng2, _ = make(store, settings, ["bad", "worse"])
    with pytest.raises(LLMBadReply):
        eng2.handle(eng2.start().session_id, "I have a headache")


def test_failed_turn_saves_nothing(store, settings):
    eng, _ = make(store, settings, error=LLMRateLimit("429"))
    sid = eng.start().session_id
    before = len(store.messages(sid))
    with pytest.raises(LLMRateLimit):
        eng.handle(sid, "I have a headache")
    assert len(store.messages(sid)) == before


def test_empty_long_and_unknown_session(store, settings):
    eng, _ = make(store, settings, [])
    sid = eng.start().session_id
    with pytest.raises(BadMessage):
        eng.handle(sid, "   ")
    with pytest.raises(BadMessage):
        eng.handle(sid, "x" * 301)
    with pytest.raises(SessionNotFound):
        eng.handle("nope", "hello")


def test_api_status_codes_and_plain_messages(store, settings):
    for exc, status, code in [(LLMRateLimit("x"), 429, "rate_limit"), (LLMKeyError("x"), 503, "key")]:
        app = create_app(settings, FakeProvider(error=exc), store)
        client = TestClient(app)
        sid = client.post("/api/session").json()["session_id"]
        r = client.post("/api/chat", json={"session_id": sid, "message": "I have a headache"})
        assert r.status_code == status and r.json()["code"] == code and "Traceback" not in r.text
    client = TestClient(create_app(settings, FakeProvider([reply("hi", "gp", "Green")]), store))
    assert client.post("/api/chat", json={"session_id": "zzz", "message": "hi"}).status_code == 404
    sid = client.post("/api/session").json()["session_id"]
    assert client.post("/api/chat", json={"session_id": sid, "message": " "}).status_code == 422
    assert client.get("/api/health").json()["status"] == "ok"


# ---- the Gemini provider itself, with a fake HTTP transport ------------------------------
def gemini(handler, retries=3):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return GeminiProvider("secret-key", "m", retries, 5, client=client, sleep=lambda s: None)


def ok_body(text="{}"):
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


def test_provider_retries_rate_limit_then_succeeds():
    seen = {"n": 0}

    def handler(req):
        seen["n"] += 1
        if seen["n"] < 3:
            return httpx.Response(429, json={"error": {"details": [{"retryDelay": "1s"}]}})
        return httpx.Response(200, json=ok_body('{"a":1}'))

    assert gemini(handler).generate("s", [{"role": "user", "text": "t"}], {}) == '{"a":1}'
    assert seen["n"] == 3


def test_provider_gives_up_after_retries_and_hides_key():
    p = gemini(lambda req: httpx.Response(429, text="slow down secret-key"))
    with pytest.raises(LLMRateLimit):
        p.generate("s", [{"role": "user", "text": "t"}], {})


def test_provider_invalid_key_is_not_retried():
    seen = {"n": 0}

    def handler(req):
        seen["n"] += 1
        return httpx.Response(400, text='{"error":{"message":"API key not valid"}}')

    with pytest.raises(LLMKeyError):
        gemini(handler).generate("s", [{"role": "user", "text": "t"}], {})
    assert seen["n"] == 1


def test_provider_offline_and_empty_reply():
    def boom(req):
        raise httpx.ConnectError("down")

    from app.llm import LLMOffline
    with pytest.raises(LLMOffline):
        gemini(boom).generate("s", [{"role": "user", "text": "t"}], {})
    with pytest.raises(LLMBadReply):
        gemini(lambda r: httpx.Response(200, json={"candidates": []})).generate("s", [{"role": "user", "text": "t"}], {})
    with pytest.raises(LLMKeyError):
        GeminiProvider("", "m").generate("s", [], {})


def test_risk_never_drops_between_turns(store, settings):
    eng, _ = make(store, settings, [reply("Please see a doctor soon.", "gp", "Amber"), reply("Fine.", "gp", "Green")])
    sid = eng.start().session_id
    assert eng.handle(sid, "I feel very tired and weak").risk_level == "Amber"
    assert eng.handle(sid, "it is a little better now").risk_level == "Amber"


def test_output_guard_is_applied_to_replies(store, settings):
    eng, _ = make(store, settings, [reply("Rest well. Take 500 mg of tablets daily.", "gp", "Green")])
    sid = eng.start().session_id
    out = eng.handle(sid, "I have a mild headache")
    assert "500" not in out.messages[0].text and eng.guard_hits == 1


def test_red_from_the_new_role_after_a_handoff_uses_that_role(store, settings):
    eng, _ = make(store, settings, [reply("Passing you on.", "psych", "Green"), reply("Please get help now.", "psych", "Red")])
    sid = eng.start().session_id
    out = eng.handle(sid, "I feel very low and empty these days")
    assert out.escalated and out.active_agent == "psych" and "Tele-MANAS" in out.urgent_message


def test_after_escalation_the_same_message_is_repeated(store, settings):
    eng, _ = make(store, settings, [])
    sid = eng.start().session_id
    first = eng.handle(sid, "I want to end my life").urgent_message
    assert eng.handle(sid, "hello").urgent_message == first


def test_takeover_prompt_does_not_repeat_the_latest_message(store, settings):
    eng, provider = make(store, settings, [reply("Passing you on.", "gastro", "Green"), reply("I have read it.", "gastro", "Green")])
    sid = eng.start().session_id
    eng.handle(sid, "my unique complaint is a burning stomach")
    assert provider.calls[1]["prompt"].count("burning stomach") == 1


def test_daily_limit_is_not_retried():
    seen = {"n": 0}

    def handler(req):
        seen["n"] += 1
        return httpx.Response(429, text='{"error":{"details":[{"quotaId":"GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}}')

    from app.llm import LLMDailyLimit
    with pytest.raises(LLMDailyLimit):
        gemini(handler).generate("s", [{"role": "user", "text": "t"}], {})
    assert seen["n"] == 1
