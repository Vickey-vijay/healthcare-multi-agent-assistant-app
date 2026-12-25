"""FastAPI application: the chat API and the built React screen."""
import logging
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .agents import AGENTS
from . import window_watch
from .config import Settings, load_settings
from .llm import GeminiProvider, LLMError, LLMKeyError, LLMRateLimit, Provider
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
    provider = provider or GeminiProvider(settings.gemini_api_key, settings.gemini_model,
                                          settings.llm_retries, settings.llm_timeout_s,
                                          min_interval_s=settings.llm_min_interval_s)
    engine = Orchestrator(store, provider, settings)
    app = FastAPI(title="Preliminary Healthcare Consultation Assistant")

    @app.get("/api/health")
    def health():
        return {"status": "ok", "model": settings.gemini_model, "key_present": bool(settings.gemini_api_key),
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

    if STATIC_DIR.exists():
        app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

        @app.api_route("/", methods=["GET", "HEAD"])
        def index():
            return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})

    return app


def _error(status: int, message: str, code: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": message, "code": code})


def get_app() -> FastAPI:
    """Entry point for uvicorn: `uvicorn app.main:get_app --factory`."""
    app = create_app()
    window_watch.start_if_enabled()  # ends the server when the run.bat window is closed (only if STOP_WITH_WINDOW=1)
    return app
