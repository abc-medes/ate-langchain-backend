import logging
import os

from dotenv import load_dotenv

# Load environment variables from a local .env file when present.
load_dotenv()

logger = logging.getLogger(__name__)

# ── OpenAI / LangSmith ────────────────────────────────────────────────────────
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
LANGSMITH_TRACING_V2 = os.getenv("LANGSMITH_TRACING_V2", "false")
LANGSMITH_API_KEY = os.getenv("LANGSMITH_API_KEY")

# ── Supabase ──────────────────────────────────────────────────────────────────
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_PRIVATE_KEY = os.getenv("SUPABASE_PRIVATE_KEY")

# ── Redis ─────────────────────────────────────────────────────────────────────
# In production a single connection URL is provided; locally we fall back to
# discrete host/port settings.
REDIS_URL = os.getenv("REDIS_URL")
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))


def validate() -> None:
    """Warn loudly about missing required configuration at startup.

    Misconfiguration is logged rather than raised so the service can still boot
    and surface a clear diagnostic instead of crashing opaquely.
    """
    required = {
        "OPENAI_API_KEY": OPENAI_API_KEY,
        "SUPABASE_URL": SUPABASE_URL,
        "SUPABASE_PRIVATE_KEY": SUPABASE_PRIVATE_KEY,
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        logger.warning("Missing required environment variables: %s", ", ".join(missing))
