"""Monitor de Empleabilidad Minera - Paquete principal."""

from __future__ import annotations

from monitor.classifier import ClassifierEngine

# Backward compatibility - re-exportar desde monitor.classifier
# (deterministic_decision ahora es método de ClassifierEngine)
from monitor.classifier import ClassifierEngine as _ClassifierEngine
from monitor.cli import log, main
from monitor.config import Config, config
from monitor.orchestrator import MonitorOrchestrator
from monitor.patterns import ClassifierPatterns

# Backward compatibility - re-exportar desde monitor.state
from monitor.state import (
    DEFAULT_STATE_FILE,
    FIRST_RUN_ALERT_DAYS,
    KEEP_ALERT_FINGERPRINTS,
    KEEP_SEEN,
    STATE_VERSION,
    alert_fingerprint_keys,
    empty_state,
    load_state,
    save_state,
    state_key,
)
from monitor.telegram import (
    TelegramError,
    detect_chat_id,
    format_alert,
    send_telegram_message,
    test_telegram,
)

__version__ = "1.3.0"
__all__ = [
    "main",
    "log",
    "config",
    "Config",
    "ClassifierEngine",
    "ClassifierPatterns",
    "MonitorOrchestrator",
    "load_state",
    "save_state",
    "empty_state",
    "STATE_VERSION",
    "DEFAULT_STATE_FILE",
    "FIRST_RUN_ALERT_DAYS",
    "KEEP_SEEN",
    "KEEP_ALERT_FINGERPRINTS",
    "state_key",
    "alert_fingerprint_keys",
    "send_telegram_message",
    "test_telegram",
    "detect_chat_id",
    "format_alert",
    "TelegramError",
    "canonical_url",
    "deterministic_decision",
]

# Backward compatibility functions
def canonical_url(url):
    from monitor.state import canonical_url as _canonical_url
    return _canonical_url(url)

def deterministic_decision(post):
    """Compat: usa ClassifierEngine internamente."""
    engine = _ClassifierEngine()
    return engine.deterministic_decision(post)
