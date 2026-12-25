"""The local model (Ollama) and the switch between the local and the online model."""
import logging
import time
from typing import Any, Dict, List, Optional

import httpx

from .llm import LLMBadReply, LLMError, Provider

log = logging.getLogger("app.local")


class LLMLocalDown(LLMError):
    user_message = "The local model is not running. Please start Ollama, or switch to the online model."


class LLMLocalMissing(LLMLocalDown):
    user_message = ("The local model is not downloaded yet. Run setup.bat --model once, "
                    "or switch to the online model.")


def json_schema(schema: Any) -> Any:
    """The reply schema is written with Gemini's upper-case type names; Ollama wants plain JSON Schema."""
    if isinstance(schema, dict):
        return {k: (v.lower() if k == "type" and isinstance(v, str) else json_schema(v)) for k, v in schema.items()}
    if isinstance(schema, list):
        return [json_schema(v) for v in schema]
    return schema


class OllamaProvider:
    """Runs a model on this computer through Ollama. Nothing the patient types leaves the machine."""
    name = "local"

    def __init__(self, base_url: str, model: str, timeout_s: float = 180.0, num_ctx: int = 4096,
                 client: Optional[httpx.Client] = None):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.num_ctx = num_ctx
        self.client = client or httpx.Client(timeout=timeout_s)
        self.last_latency_s = 0.0
        self.calls = 0

    def generate(self, system: str, turns: List[Dict[str, str]], schema: Dict[str, Any]) -> str:
        body = {
            "model": self.model,
            "stream": False,
            "format": json_schema(schema),
            "keep_alive": "15m",
            "options": {"temperature": 0.3, "num_ctx": self.num_ctx},
            "messages": [{"role": "system", "content": system}] + [
                {"role": "user" if t["role"] == "user" else "assistant", "content": t["text"]} for t in turns],
        }
        started = time.perf_counter()
        try:
            resp = self.client.post(f"{self.base_url}/api/chat", json=body)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.NetworkError) as exc:
            log.warning("ollama not reachable: %s", exc)
            raise LLMLocalDown(str(exc))
        except httpx.ReadTimeout as exc:
            log.warning("ollama timed out: %s", exc)
            raise LLMError("local model timed out")
        self.last_latency_s = time.perf_counter() - started
        self.calls += 1
        if resp.status_code == 404:
            log.error("ollama model missing: %.200s", resp.text)
            raise LLMLocalMissing("model not installed")
        if resp.status_code != 200:
            log.warning("ollama http %s: %.200s", resp.status_code, resp.text)
            raise LLMError(f"ollama http {resp.status_code}")
        text = (resp.json().get("message") or {}).get("content", "").strip()
        if not text:
            raise LLMBadReply("empty local reply")
        return text


class SwitchableProvider:
    """Chooses which model answers: the local model (the default) or the online model.

    The patient's text is only sent online when the online mode is chosen on purpose. If the local model
    fails, the error is shown; there is no silent fallback to the online model. An old setting "auto" is
    treated as "local".
    """
    name = "switch"
    MODES = ("local", "online")

    def __init__(self, local: Provider, online: Provider, mode: str = "local"):
        self.local, self.online = local, online
        if mode not in self.MODES:
            log.warning("model mode %r is not available; using local", mode)
            mode = "local"
        self.mode = mode
        self.last_used = ""

    def set_mode(self, mode: str) -> None:
        if mode not in self.MODES:
            raise ValueError("mode must be local or online")
        self.mode = mode

    def generate(self, system: str, turns: List[Dict[str, str]], schema: Dict[str, Any]) -> str:
        provider = self.online if self.mode == "online" else self.local
        text = provider.generate(system, turns, schema)
        self.last_used = provider.name
        return text
