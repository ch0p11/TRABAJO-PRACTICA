"""Gestión de estado persistente y deduplicación."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

from monitor.config import config
from sources import SOURCE_NAMES
from sources.base import fold

# Backward compatibility constants
DEFAULT_STATE_FILE = config.state_file
FIRST_RUN_ALERT_DAYS = config.first_run_alert_days


STATE_VERSION = 2
KEEP_SEEN = config.keep_seen
KEEP_ALERT_FINGERPRINTS = config.keep_alert_fingerprints

# Fuentes nuevas cuyo PRIMER barrido sí se revisa y alerta
CATCHUP_SOURCES = {"chiletrabajos", "firstjob", "bne"}

_GENERIC_COMPANIES = {
    "confidencial",
    "empresa confidencial",
    "importante empresa",
    "empresa lider",
    "reconocida empresa",
    "prestigiosa empresa",
}


def empty_state() -> dict[str, Any]:
    return {
        "version": STATE_VERSION,
        "seen": {},
        "initialized_sources": [],
        "alert_fingerprints": {},
        "startup_notified": False,
    }


def state_key(source_id: str, item_id: Any) -> str:
    return f"{source_id}:{item_id}"


def canonical_url(url: Any) -> str:
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        p = urlparse(raw)
        if p.scheme not in ("http", "https") or not p.netloc:
            return ""
        netloc = p.netloc.lower()
        if netloc.startswith("www."):
            netloc = netloc[4:]
        path = p.path.rstrip("/") or "/"
        path = path.lower()
        scheme = "https"
        return urlunparse((scheme, netloc, path, "", "", ""))
    except Exception:
        return ""


def _first_location_token(location: Any) -> str:
    from sources.base import fold
    folded = fold(location)
    if not folded:
        return ""
    return re.split(r"[,/|]", folded, maxsplit=1)[0].strip()


def alert_fingerprint_keys(item: dict[str, Any]) -> list[str]:
    """Claves para no alertar dos veces el mismo aviso desde fuentes distintas."""
    keys: list[str] = []
    url = canonical_url(item.get("link"))
    if url:
        keys.append("u:" + hashlib.sha1(url.encode("utf-8")).hexdigest()[:20])
    title = fold(item.get("title"))
    company = fold(item.get("company"))
    if title and company:
        comp_re = re.escape(company)
        title = re.sub(
            rf"^(?:{comp_re})\s*[-–—|:]\s*|\s*[-–—|:]\s*(?:{comp_re})$",
            "",
            title,
        ).strip()
    if title and company and len(title) >= 8 and company not in _GENERIC_COMPANIES:
        raw = "|".join([title, company])
        keys.append("t:" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20])
    return keys


def load_state(path: Path) -> tuple[dict[str, Any], bool]:
    """Devuelve (estado, existía). Migra el formato v1 a v2."""
    if not path.exists():
        return empty_state(), False
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("estado inválido")
    except Exception as exc:
        print(
            f"[{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%SZ')}] "
            f"Estado ilegible en {path} ({exc}); se reinicia"
        )
        return empty_state(), False

    migrated = False
    raw_seen = data.get("seen")
    if not isinstance(raw_seen, dict):
        raw_seen = {}
    new_seen: dict[str, str] = {}
    for k, v in raw_seen.items():
        ks = str(k)
        if ks.isdigit():
            new_seen[state_key("chilepaisminero", ks)] = str(v or "")
            migrated = True
        else:
            new_seen[ks] = str(v or "")
    if data.get("version") != STATE_VERSION:
        migrated = True
    data["version"] = STATE_VERSION
    data["seen"] = new_seen

    init = data.get("initialized_sources")
    if not isinstance(init, list):
        init = []
        migrated = True
    init_set = {str(x) for x in init if str(x) in SOURCE_NAMES}
    for k in new_seen:
        sid = k.split(":", 1)[0]
        if sid in SOURCE_NAMES and sid not in init_set:
            init_set.add(sid)
            migrated = True
    if any(
        k.startswith("chilepaisminero:") for k in new_seen
    ) and "chilepaisminero" not in init_set:
        init_set.add("chilepaisminero")
        migrated = True
    data["initialized_sources"] = sorted(init_set)

    fps = data.get("alert_fingerprints")
    if not isinstance(fps, dict):
        data["alert_fingerprints"] = {}
        if raw_seen:
            migrated = True
    data["startup_notified"] = bool(data.get("startup_notified", False))
    data["_migrated"] = migrated
    return data, True


def save_state(path: Path, state: dict[str, Any]) -> None:
    state.pop("_migrated", None)
    state["version"] = STATE_VERSION
    seen: dict[str, str] = state.get("seen", {})
    if len(seen) > KEEP_SEEN:
        ordered = sorted(seen.items(), key=lambda kv: kv[1] or "", reverse=True)[:KEEP_SEEN]
        state["seen"] = dict(ordered)
    fps: dict[str, str] = state.get("alert_fingerprints", {})
    if len(fps) > KEEP_ALERT_FINGERPRINTS:
        ordered_fps = sorted(
            fps.items(), key=lambda kv: kv[1] or "", reverse=True
        )[:KEEP_ALERT_FINGERPRINTS]
        state["alert_fingerprints"] = dict(ordered_fps)
    state["initialized_sources"] = sorted(set(state.get("initialized_sources") or []))
    state["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    tmp.replace(path)
