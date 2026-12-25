"""The AI model provider. Everything that talks to Gemini lives here.

Errors are turned into small typed exceptions with a plain-English message for the patient.
The technical detail goes to the log only.
"""
import json
import logging
import re
import threading
import time
from typing import Any, Dict, List, Optional, Protocol

import httpx

log = logging.getLogger("app.llm")

API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"


class LLMError(Exception):
    """Base class. `user_message` is safe to show to the patient."""
    user_message = "The assistant could not answer just now. Please try again in a moment."


class LLMKeyError(LLMError):
    user_message = "The AI service key is missing or not accepted. Please ask the owner to check the key."


class LLMRateLimit(LLMError):
    user_message = "The AI service is busy right now. Please wait a few seconds and send your message again."


class LLMDailyLimit(LLMRateLimit):
    user_message = "The free daily limit of the AI service has been reached. Please try again tomorrow."


class LLMOffline(LLMError):
    user_message = "Cannot reach the AI service. Please check the internet connection and try again."


class LLMBadReply(LLMError):
    user_message = "The assistant gave an answer I could not read. Please send your message again."


class Provider(Protocol):
    name: str

    def generate(self, system: str, turns: List[Dict[str, str]], schema: Dict[str, Any]) -> str:
        """Return the raw JSON text of one reply."""


# The JSON shape every agent must return.
REPLY_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "reply": {"type": "STRING"},
        "next_agent": {"type": "STRING"},
        "risk_level": {"type": "STRING", "enum": ["Green", "Amber", "Red"]},
        "case_update": {
            "type": "OBJECT",
            "properties": {
                "symptoms": {"type": "ARRAY", "items": {"type": "STRING"}},
                "duration_severity": {"type": "STRING"},
                "answers_given": {"type": "ARRAY", "items": {"type": "STRING"}},
                "advice_given": {"type": "ARRAY", "items": {"type": "STRING"}},
            },
        },
    },
    "required": ["reply", "next_agent", "risk_level", "case_update"],
}


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str, retries: int = 3, timeout_s: float = 40.0,
                 client: Optional[httpx.Client] = None, sleep=time.sleep, min_interval_s: float = 0.0):
        self.api_key = api_key
        self.model = model
        self.retries = max(1, retries)
        self.client = client or httpx.Client(timeout=timeout_s)
        self._sleep = sleep
        self.last_latency_s = 0.0
        self.calls = 0
        self.min_interval_s = min_interval_s  # spacing between calls, to stay under a per-minute quota
        self._last_call_at = 0.0
        self._gate = threading.Lock()

    def generate(self, system: str, turns: List[Dict[str, str]], schema: Dict[str, Any]) -> str:
        if not self.api_key:
            raise LLMKeyError("no API key configured")
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": t["role"], "parts": [{"text": t["text"]}]} for t in turns],
            "generationConfig": {
                "temperature": 0.3,
                "responseMimeType": "application/json",
                "responseSchema": schema,
                "thinkingConfig": {"thinkingBudget": 0},
            },
        }
        url = f"{API_ROOT}/{self.model}:generateContent"
        headers = {"x-goog-api-key": self.api_key, "content-type": "application/json"}
        last: Optional[LLMError] = None
        for attempt in range(1, self.retries + 1):
            with self._gate:  # one call at a time through the spacing check, so concurrent patients share it
                wait = self.min_interval_s - (time.monotonic() - self._last_call_at)
                if wait > 0:
                    self._sleep(wait)
                self._last_call_at = time.monotonic()
            started = time.perf_counter()
            try:
                resp = self.client.post(url, headers=headers, json=body)
            except (httpx.ConnectError, httpx.ReadTimeout, httpx.ConnectTimeout, httpx.NetworkError) as exc:
                log.warning("gemini network error attempt %d: %s", attempt, exc)
                last = LLMOffline(str(exc))
                self._backoff(attempt, None)
                continue
            self.last_latency_s = time.perf_counter() - started
            self.calls += 1
            if resp.status_code == 200:
                return self._extract_text(resp.json())
            detail = resp.text[:300].replace(self.api_key, "***")
            log.warning("gemini http %s attempt %d: %s", resp.status_code, attempt, detail)
            if resp.status_code in (400, 401, 403) and ("API key" in resp.text or "API_KEY" in resp.text
                                                          or resp.status_code in (401, 403)):
                raise LLMKeyError(detail)
            if resp.status_code == 429:
                if "PerDay" in resp.text:  # a daily quota will not recover within a retry
                    raise LLMDailyLimit(detail)
                last = LLMRateLimit(detail)
                self._backoff(attempt, _retry_delay(resp.text))
                continue
            if resp.status_code >= 500:
                last = LLMError(detail)
                self._backoff(attempt, None)
                continue
            raise LLMError(detail)
        assert last is not None
        raise last

    def _backoff(self, attempt: int, hinted: Optional[float]) -> None:
        if attempt >= self.retries:
            return
        delay = min(hinted if hinted else 2 ** attempt, 25.0)
        self._sleep(delay)

    @staticmethod
    def _extract_text(data: Dict[str, Any]) -> str:
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts).strip()
        except (KeyError, IndexError, TypeError):
            reason = (data.get("promptFeedback") or {}).get("blockReason", "no candidates")
            raise LLMBadReply(f"empty reply ({reason})")
        if not text:
            raise LLMBadReply("empty text")
        return text


def _retry_delay(body: str) -> Optional[float]:
    """Gemini says how long to wait in a 'retryDelay': '12s' field."""
    match = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', body)
    return float(match.group(1)) + 0.5 if match else None


def parse_json_reply(raw: str) -> Dict[str, Any]:
    """Parse the model's JSON, tolerating a code fence or text around the object."""
    text = raw.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.S)
    if fence:
        text = fence.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                pass
    raise LLMBadReply("not valid JSON")
