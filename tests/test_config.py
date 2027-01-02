"""Tests for configuration loading."""

import pytest
import os
import yaml
from pathlib import Path
from monitor import DEFAULT_STATE_FILE, FIRST_RUN_ALERT_DAYS, KEEP_SEEN, KEEP_ALERT_FINGERPRINTS


def test_env_vars_with_defaults(monkeypatch):
    """Test that environment variables work with defaults as used in monitor.py."""
    # Test that env vars override defaults
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("CHILETRABAJOS_MAX_DETAILS", "4")
    
    # These are the actual values used in monitor.py
    token = os.getenv("TELEGRAM_BOT_TOKEN") or ""
    max_details = int(os.getenv("CHILETRABAJOS_MAX_DETAILS", "8"))
    
    assert token == "123:abc"
    assert max_details == 4


def test_defaults_when_env_missing():
    """Test that defaults are used when env vars are not set."""
    # Ensure env vars are not set
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("CHILETRABAJOS_MAX_DETAILS", raising=False)
    
    token = os.getenv("TELEGRAM_BOT_TOKEN") or ""
    max_details = int(os.getenv("CHILETRABAJOS_MAX_DETAILS", "8"))
    
    assert token == ""
    assert max_details == 8
    monkeypatch.undo()


def test_config_yaml_structure():
    """Test that config.yaml has expected structure."""
    config_path = Path("config.yaml")
    config = yaml.safe_load(config_path.read_text())

    # Check main sections exist
    assert "telegram" in config
    assert "gemini" in config
    assert "sources" in config
    assert "filters" in config
    assert "state" in config
    assert "logging" in config

    # Check telegram section
    assert "bot_token" in config["telegram"]
    assert "chat_id" in config["telegram"]

    # Check gemini section
    assert "api_key" in config["gemini"]
    assert "model" in config["gemini"]
    assert "enabled" in config["gemini"]

    # Check sources section
    expected_sources = [
        "chiletrabajos", "computrabajo", "laborum", "trabajando",
        "linkedin", "firstjob", "bne", "chilepaisminero",
        "portalminero", "trabajaenmineria", "contutalento", "conectaceim"
    ]
    for source in expected_sources:
        assert source in config["sources"]

    # Check filters section
    assert "keywords_include" in config["filters"]
    assert "keywords_exclude" in config["filters"]
    assert "target_careers" in config["filters"]
    assert "experience_max_years" in config["filters"]

    # Check state section
    assert "file" in config["state"]
    assert "first_run_alert_days" in config["state"]
    assert "keep_seen" in config["state"]
    assert "keep_alert_fingerprints" in config["state"]


def test_env_example_exists():
    """Test that .env.example exists and has required variables."""
    env_example = Path(".env.example")
    assert env_example.exists()

    content = env_example.read_text(encoding="utf-8")
    required_vars = [
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
    ]
    for var in required_vars:
        assert var in content