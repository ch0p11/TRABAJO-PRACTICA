"""Carga de configuración desde config.yaml y variables de entorno."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

# Backward compatibility constants
DEFAULT_STATE_FILE = Path(__file__).resolve().parents[2] / "state" / "seen.json"
FIRST_RUN_ALERT_DAYS = 7
KEEP_SEEN = 15000
KEEP_ALERT_FINGERPRINTS = 8000


class Config:
    """Configuración centralizada con interpolación de variables de entorno."""

    def __init__(self, config_path: Path | None = None):
        self.config_path = config_path or Path(__file__).resolve().parents[2] / "config.yaml"
        self._data = self._load()

    def _load(self) -> dict[str, Any]:
        if not self.config_path.exists():
            return {}
        try:
            text = self.config_path.read_text(encoding="utf-8")
            # Interpolación simple de variables de entorno: ${VAR:-default}
            def replace_env(match: re.Match[str]) -> str:
                var_expr = match.group(1)
                if ":-" in var_expr:
                    var, default = var_expr.split(":-", 1)
                    return os.getenv(var, default)
                return os.getenv(var_expr, "")
            import re
            text = re.sub(r"\$\{([^}]+)\}", replace_env, text)
            return yaml.safe_load(text) or {}
        except Exception:
            return {}

    def get(self, key: str, default: Any = None) -> Any:
        """Obtiene valor usando notación de punto (ej: 'telegram.bot_token')."""
        parts = key.split(".")
        data = self._data
        for part in parts:
            if isinstance(data, dict) and part in data:
                data = data[part]
            else:
                return default
        return data

    def get_source_config(self, source_id: str) -> dict[str, Any]:
        """Configuración específica de una fuente con defaults."""
        defaults = {
            "max_details": 8,
            "pages": 2,
        }
        source_config = self.get(f"sources.{source_id}", {})
        return {**defaults, **source_config}

    @property
    def telegram_bot_token(self) -> str:
        return self.get("telegram.bot_token", "") or os.getenv("TELEGRAM_BOT_TOKEN", "")

    @property
    def telegram_chat_id(self) -> str:
        return self.get("telegram.chat_id", "") or os.getenv("TELEGRAM_CHAT_ID", "")

    @property
    def gemini_api_key(self) -> str:
        return self.get("gemini.api_key", "") or os.getenv("GEMINI_API_KEY", "")

    @property
    def gemini_model(self) -> str:
        return self.get("gemini.model", "gemini-2.5-flash") or os.getenv(
            "GEMINI_MODEL", "gemini-2.5-flash"
        )

    @property
    def gemini_enabled(self) -> bool:
        return self.get("gemini.enabled", True)  # type: ignore[no-any-return]

    @property
    def state_file(self) -> Path:
        base = Path(__file__).resolve().parents[2]
        return base / self.get("state.file", "state/seen.json")  # type: ignore[no-any-return]

    @property
    def first_run_alert_days(self) -> int:
        return int(
            self.get("state.first_run_alert_days", 7)
            or os.getenv("FIRST_RUN_ALERT_DAYS", "7")
        )

    @property
    def keep_seen(self) -> int:
        return int(self.get("state.keep_seen", 15000))

    @property
    def keep_alert_fingerprints(self) -> int:
        return int(self.get("state.keep_alert_fingerprints", 8000))


# Instancia global por conveniencia
config = Config()
