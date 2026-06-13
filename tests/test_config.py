"""Tests for startup config validation."""

import importlib
import logging


def _reload_config(monkeypatch, **env):
    """Reload the config module with a controlled environment."""
    for key in ("OPENAI_API_KEY", "SUPABASE_URL", "SUPABASE_PRIVATE_KEY"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    import ai_backend.config as config

    return importlib.reload(config)


def test_validate_warns_on_missing_vars(monkeypatch, caplog):
    config = _reload_config(monkeypatch)  # nothing set
    with caplog.at_level(logging.WARNING):
        config.validate()
    assert any("Missing required environment variables" in r.message for r in caplog.records)


def test_validate_is_quiet_when_all_present(monkeypatch, caplog):
    config = _reload_config(
        monkeypatch,
        OPENAI_API_KEY="x",
        SUPABASE_URL="https://example.supabase.co",
        SUPABASE_PRIVATE_KEY="y",
    )
    with caplog.at_level(logging.WARNING):
        config.validate()
    assert not any("Missing required" in r.message for r in caplog.records)


def test_redis_port_defaults_to_int(monkeypatch):
    config = _reload_config(monkeypatch)
    assert isinstance(config.REDIS_PORT, int)
