"""FastAPI application: the chat API and the built React screen."""
import logging
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .agents import AGENTS
from . import window_watch
from .config import Settings, load_settings
from .llm import GeminiProvider, LLMError, LLMKeyError, LLMRateLimit, Provider
from .local import OllamaProvider, SwitchableProvider
from .orchestrator import BadMessage, Orchestrator, SessionNotFound
from .schemas import ChatRequest, ChatResponse
from .store import Store

STATIC_DIR = Path(__file__).resolve().parent / "static"


def setup_logging(path: Path) -> None:
    """Write a timestamped log file; patient text is never logged, only technical detail."""
    path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO, force=True,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(path, encoding="utf-8"), logging.StreamHandler()],
    )


def create_app(settings: Optional[Settings] = None, provider: Optional[Provider] = None,
               store: Optional[Store] = None) -> FastAPI:
    settings = settings or load_settings()
    setup_logging(settings.log_path)
    store = store or Store(settings.db_path)
    if provider is None:
        provider = SwitchableProvider(
            OllamaProvider(settings.ollama_url, settings.ollama_model, settings.ollama_timeout_s, settings.ollama_num_ctx),
            GeminiProvider(settings.gemini_api_key, settings.gemini_model, settings.llm_retries,
                           settings.llm_timeout_s, min_interval_s=settings.llm_min_interval_s),
            settings.provider_mode)
    engine = Orchestrator(store, provider, settings)
    app = FastAPI(title="Preliminary Healthcare Consultation Assistant")

    @app.get("/api/health")
    def health():
        return {"status": "ok", "model": settings.gemini_model, "local_model": settings.ollama_model,
                "provider_mode": getattr(provider, "mode", "online"), "key_present": bool(settings.gemini_api_key),
                "agents": [{"id": a.id, "name": a.name, "specialty": a.specialty} for a in AGENTS.values()]}

    @app.post("/api/session", response_model=ChatResponse)
    def new_session():
        return engine.start()

    @app.post("/api/chat", response_model=ChatResponse)
    def chat(req: ChatRequest):
        try:
            return engine.handle(req.session_id, req.message)
        except BadMessage as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        except SessionNotFound:
            raise HTTPException(status_code=404, detail="This consultation was not found. Please start a new one.")
        except LLMKeyError as exc:
            logging.getLogger("app").error("key problem: %s", exc)
            return _error(503, exc.user_message, "key")
        except LLMRateLimit as exc:
            logging.getLogger("app").warning("rate limited: %s", exc)
            return _error(429, exc.user_message, "rate_limit")
        except LLMError as exc:
            logging.getLogger("app").error("model error: %s", exc)
            return _error(503, exc.user_message, "model")

    @app.get("/api/provider")
    def get_provider():
        return {"mode": getattr(provider, "mode", "online"), "modes": list(SwitchableProvider.MODES),
                "local_model": settings.ollama_model, "online_model": settings.gemini_model}

    @app.post("/api/provider")
    def set_provider(req: ProviderRequest):
        if not hasattr(provider, "set_mode"):
            raise HTTPException(status_code=409, detail="The model cannot be switched in this setup.")
        try:
            provider.set_mode(req.mode)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        logging.getLogger("app").info("model mode set to %s", req.mode)
        return get_provider()

    @app.post("/api/history")
    def history(req: HistoryRequest):
        """Summaries of the consultations whose IDs this browser remembers (the IDs are random, so
        nobody can list other people's consultations)."""
        return {"consultations": store.summaries(req.session_ids[:50])}

    @app.get("/api/history/{session_id}")
    def history_one(session_id: str):
        state = store.get_session(session_id)
        if state is None:
            raise HTTPException(status_code=404, detail="This consultation was not found.")
        return {"session_id": session_id, "risk_level": state["risk_level"], "escalated": state["escalated"],
                "case_summary": state["case"],
                "messages": [{**m, "agent_name": AGENTS[m["agent_id"]].name if m.get("agent_id") in AGENTS else None}
                             for m in store.messages(session_id)]}

    @app.delete("/api/history/{session_id}")
    def history_delete(session_id: str):
        if not store.delete_session(session_id):
            raise HTTPException(status_code=404, detail="This consultation was not found.")
        return {"deleted": True}

    if STATIC_DIR.exists():
        app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

        @app.api_route("/", methods=["GET", "HEAD"])
        def index():
            return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})

    return app


class ProviderRequest(BaseModel):
    mode: str


class HistoryRequest(BaseModel):
    session_ids: List[str]


def _error(status: int, message: str, code: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": message, "code": code})


def get_app() -> FastAPI:
    """Entry point for uvicorn: `uvicorn app.main:get_app --factory`."""
    app = create_app()
    window_watch.start_if_enabled()  # ends the server when the run.bat window is closed (only if STOP_WITH_WINDOW=1)
    return app
