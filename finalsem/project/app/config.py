"""Settings read from the environment (and a .env file next to the project)."""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_model: str
    db_path: Path
    log_path: Path
    max_history_turns: int
    max_message_chars: int
    llm_retries: int
    llm_timeout_s: float
    llm_min_interval_s: float
    provider_mode: str
    ollama_url: str
    ollama_model: str
    ollama_timeout_s: float
    ollama_num_ctx: int
    emergency_number: str
    crisis_line: str


def load_settings() -> Settings:
    """Build the settings; the key may be named GEMINI_API_KEY or Gemini_API."""
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("Gemini_API") or ""
    return Settings(
        gemini_api_key=key.strip(),
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite"),
        db_path=Path(os.environ.get("DB_PATH", ROOT / "data" / "consultations.db")),
        log_path=Path(os.environ.get("LOG_PATH", ROOT / "app.log")),
        max_history_turns=int(os.environ.get("MAX_HISTORY_TURNS", "12")),
        max_message_chars=int(os.environ.get("MAX_MESSAGE_CHARS", "1500")),
        llm_retries=int(os.environ.get("LLM_RETRIES", "3")),
        llm_timeout_s=float(os.environ.get("LLM_TIMEOUT_S", "60")),
        llm_min_interval_s=float(os.environ.get("LLM_MIN_INTERVAL_S", "0")),
        provider_mode=os.environ.get("PROVIDER_MODE", "local"),
        ollama_url=os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"),
        ollama_model=os.environ.get("OLLAMA_MODEL", "llama3.2:3b"),
        ollama_timeout_s=float(os.environ.get("OLLAMA_TIMEOUT_S", "180")),
        ollama_num_ctx=int(os.environ.get("OLLAMA_NUM_CTX", "4096")),
        emergency_number=os.environ.get("EMERGENCY_NUMBER", "112"),
        crisis_line=os.environ.get("CRISIS_LINE", "Tele-MANAS 14416"),
    )
