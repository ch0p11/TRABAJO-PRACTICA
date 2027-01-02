"""Tests for configuration loading."""

import pytest
import tempfile
from pathlib import Path
import yaml


def test_config_yaml_loads_with_env_override(monkeypatch):
    """Test that config.yaml loads and respects environment variable overrides."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("CHILETRABAJOS_MAX_DETAILS", "4")

    with tempfile.TemporaryDirectory() as tmp:
        config_path = Path(tmp) / "config.yaml"
        config_path.write_text("""
        telegram:
          bot_token: "${TELEGRAM_BOT_TOKEN}"
        sources:
          chiletrabajos:
            max_details: ${CHILETRABAJOS_MAX_DETAILS:-8}
        """)

        config = yaml.safe_load(config_path.read_text())
        assert config["telegram"]["bot_token"] == "123:abc"
        assert config["sources"]["chiletrabajos"]["max_details"] == 4


def test_config_yaml_defaults_when_env_missing():
    """Test that defaults are used when env vars are not set."""
    with tempfile.TemporaryDirectory() as tmp:
        config_path = Path(tmp) / "config.yaml"
        config_path.write_text("""
        sources:
          chiletrabajos:
            max_details: ${CHILETRABAJOS_MAX_DETAILS:-8}
        """)

        config = yaml.safe_load(config_path.read_text())
        assert config["sources"]["chiletrabajos"]["max_details"] == 8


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

    content = env_example.read_text()
    required_vars = [
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
    ]
    for var in required_vars:
        assert var in content