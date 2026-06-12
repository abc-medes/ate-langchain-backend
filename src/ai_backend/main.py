import logging
import os

import uvicorn
from fastapi import FastAPI, Request

from ai_backend import config
from ai_backend.routers import body_state_socket, chat, vector

logger = logging.getLogger(__name__)


def configure_logging() -> None:
    """Configure application-wide structured logging.

    The log level is controlled by the ``LOG_LEVEL`` environment variable and
    defaults to ``INFO``. Set ``LOG_LEVEL=DEBUG`` locally for verbose traces.
    """
    level = os.environ.get("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


configure_logging()
config.validate()

app = FastAPI(title="AI Backend API")


@app.middleware("http")
async def add_charset_middleware(request: Request, call_next):
    """Ensure text responses advertise a UTF-8 charset for non-ASCII content."""
    response = await call_next(request)

    content_type = response.headers.get("content-type", "")
    if content_type.startswith("text/") and "charset" not in content_type:
        response.headers["content-type"] = f"{content_type}; charset=utf-8"

    return response


# Register routers
app.include_router(chat.router, prefix="/api")
app.include_router(body_state_socket.router, prefix="")
app.include_router(vector.router, prefix="/api/vector")


@app.get("/")
def health_check():
    return {"status": "ok", "message": "AI Backend is running"}


def start() -> None:
    """Entry point for launching the Uvicorn server.

    Honours the ``PORT`` (Railway) and ``ENV`` environment variables. Hot
    reload is enabled only outside production to avoid restart loops on deploy.
    """
    port = int(os.environ.get("PORT", 8080))
    reload = os.environ.get("ENV", "development").lower() != "production"
    logger.info("Starting AI Backend on port %s (reload=%s)", port, reload)
    uvicorn.run("ai_backend.main:app", host="0.0.0.0", port=port, reload=reload)


if __name__ == "__main__":
    start()
