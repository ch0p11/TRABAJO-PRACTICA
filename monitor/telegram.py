"""Cliente Telegram para envío de alertas."""

from __future__ import annotations

import html
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import requests

from monitor.config import config


TG_API = "https://api.telegram.org/bot{token}/{method}"
TYPE_LABEL = {
    "practica": "🎓 Práctica / memoria (desactivado)",
    "aprendiz": "🧑‍🏭 Trabajo aprendiz / trainee / junior",
}


class TelegramError(RuntimeError):
    pass


def tg_call(token: str, method: str, payload: Dict[str, Any], timeout: int = 25) -> Dict[str, Any]:
    url = TG_API.format(token=token, method=method)
    last_exc: Optional[Exception] = None
    for attempt in range(3):
        try:
            resp = requests.post(url, json=payload, timeout=timeout)
            try:
                data = resp.json()
            except ValueError:
                raise TelegramError(f"Telegram HTTP {resp.status_code}")
            if data.get("ok"):
                return data  # type: ignore[no-any-return]
            retry_after = (data.get("parameters") or {}).get("retry_after")
            if resp.status_code == 429 and retry_after and attempt < 2:
                time.sleep(min(int(retry_after), 30) + 1)
                continue
            raise TelegramError(
                f"{data.get('error_code', resp.status_code)}: {data.get('description', 'error')}"
            )
        except TelegramError:
            raise
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise TelegramError(f"Error de red con Telegram: {last_exc}")


def detect_chat_id(token: str) -> Optional[Dict[str, Any]]:
    """Busca el último chat que le escribió al bot (getUpdates)."""
    try:
        data = tg_call(
            token,
            "getUpdates",
            {"timeout": 0, "allowed_updates": ["message", "edited_message", "channel_post"]},
            timeout=20,
        )
    except TelegramError as exc:
        print(f"[{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%SZ')}] No se pudo consultar getUpdates: {exc}")
        return None
    for upd in reversed(data.get("result") or []):
        for key in ("message", "edited_message", "channel_post"):
            msg = upd.get(key)
            if msg and msg.get("chat"):
                chat = msg["chat"]
                return {
                    "id": str(chat.get("id")),
                    "type": chat.get("type"),
                    "name": chat.get("title") or chat.get("first_name") or chat.get("username") or "",
                    "username": chat.get("username") or "",
                }
    return None


def _display_date(date_local: Any) -> str:
    fecha = str(date_local or "").strip().replace("T", " ")[:16].strip()
    if len(fecha) == 16 and fecha.endswith(" 00:00"):
        fecha = fecha[:10]
    return fecha


def format_alert(post: Dict[str, Any], decision: Dict[str, Any]) -> str:
    tipo = decision.get("tipo", "practica")
    etiqueta = TYPE_LABEL.get(tipo, "Oportunidad")
    resumen = (decision.get("resumen") or post.get("excerpt") or post.get("content") or "").strip()
    if len(resumen) > 500:
        resumen = resumen[:497].rstrip() + "…"
    fecha = _display_date(post.get("date_local", ""))
    fuente = str(post.get("source_name") or post.get("source_id", ""))
    origin = str(post.get("origin") or "").strip()
    if origin and fold(origin) not in fold(fuente):
        fuente = f"{fuente} · {origin}" if fuente else origin
    lines = [
        "🚨 <b>Nueva oportunidad detectada</b>",
        etiqueta,
        "",
        f"📌 <b>{html.escape(str(post.get('title') or ''))}</b>",
    ]
    company = str(post.get("company") or "").strip()
    location = str(post.get("location") or "").strip()
    if company:
        lines.append(f"🏢 {html.escape(company)}")
    if location:
        lines.append(f"📍 {html.escape(location)}")
    if fecha:
        lines.append(f"🗓️ {html.escape(fecha)} hrs")
    if resumen:
        lines.append(f"📝 {html.escape(resumen)}")
    if fuente:
        lines.append(f"🏷️ Fuente: {html.escape(fuente)}")
    lines.append(f"🔗 {html.escape(str(post.get('link') or ''))}")
    return "\n".join(lines)


def send_telegram_message(token: str, chat_id: str, text: str) -> None:
    tg_call(
        token,
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        },
    )


def test_telegram(token: str, chat_id: str) -> bool:
    """Envía mensaje de prueba."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    ok_text = (
        "✅ <b>Prueba del monitor de trabajo junior en minería</b>\n\n"
        "Si recibes este mensaje, las alertas de trabajo aprendiz/trainee/junior "
        "para ingeniería de minas llegarán a este chat.\n"
        "(Las alertas de práctica y memoria están desactivadas.)\n"
        f"🕒 {now}"
    )
    try:
        send_telegram_message(token, chat_id, ok_text)
        return True
    except TelegramError:
        return False


def startup_message(token: str, chat_id: str, num_sources: int, first_run_days: int) -> bool:
    """Envía mensaje de bienvenida en primer run."""
    try:
        send_telegram_message(
            token,
            chat_id,
            "🟢 <b>Monitor de trabajo junior en minería activo</b>\n\n"
            f"Revisaré varias veces por hora {num_sources} fuentes (portales de empleo, bolsas públicas y "
            "medios mineros) y te avisaré cuando aparezcan trabajos de aprendiz, trainee, "
            "junior, graduados o sin experiencia para el perfil de ingeniería civil de minas.\n"
            "Las prácticas y memorias ya no se monitorean.\n"
            f"⚠️ Revisión inicial: solo se alertan publicaciones de los últimos {first_run_days} días.",
        )
        return True
    except TelegramError:
        return False


def fold(text: Any) -> str:
    import unicodedata
    norm = unicodedata.normalize("NFKD", str(text or ""))
    norm = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", norm).lower().strip()


import re