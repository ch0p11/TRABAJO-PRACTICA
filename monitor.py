#!/usr/bin/env python3
"""
Monitor de oportunidades en la sección Empleabilidad de Chile País Minero.

Revisa las últimas publicaciones de la categoría "trabajo-y-capacitacion"
vía la API pública de WordPress, detecta avisos de:

  - Prácticas profesionales / memorias para Ingeniería Civil en Minas
    (o carreras de ingeniería en minas).
  - Trabajos como aprendiz / trainee / sin experiencia / programas de
    graduados en minería.

Y envía una alerta a Telegram solo cuando aparece una publicación nueva.

Uso:
  python monitor.py                 # revisión normal
  python monitor.py --dry-run       # no envía ni guarda estado
  python monitor.py --test          # envía un mensaje de prueba a Telegram
  python monitor.py --chat-id       # detecta tu chat_id (envía /start al bot)
  python monitor.py --reseed        # marca lo publicado como visto sin alertar

Variables de entorno (o archivo .env local):
  TELEGRAM_BOT_TOKEN   token del bot de BotFather (obligatorio para alertar)
  TELEGRAM_CHAT_ID     id del chat destino (si falta, se intenta detectar)
  GEMINI_API_KEY       opcional: mejora la clasificación y el resumen
  GEMINI_MODEL         opcional, por defecto gemini-2.5-flash
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# --------------------------------------------------------------------------
# Configuración
# --------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_STATE_FILE = SCRIPT_DIR / "state" / "seen.json"

CATEGORY_SLUG = os.getenv("CATEGORY_SLUG", "trabajo-y-capacitacion")
WP_BASE_URL = os.getenv("WP_BASE_URL", "https://chilepaisminero.com").rstrip("/")
PER_PAGE = 50
MAX_PAGES = 4  # hasta 200 publicaciones hacia atrás si el monitor estuvo detenido
FIRST_RUN_ALERT_DAYS = int(os.getenv("FIRST_RUN_ALERT_DAYS", "7"))
KEEP_SEEN = 1500

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def load_dotenv(path: Path) -> None:
    """Carga .env local sin sobrescribir variables ya definidas en el entorno."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_dotenv(SCRIPT_DIR / ".env")


def log(msg: str) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
    print(f"[{stamp}] {msg}", flush=True)


# --------------------------------------------------------------------------
# Texto y reglas de clasificación (deterministas)
# --------------------------------------------------------------------------

def clean_html(raw: str) -> str:
    raw = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw or "", flags=re.S | re.I)
    raw = re.sub(r"<[^>]+>", " ", raw)
    raw = html.unescape(raw)
    return re.sub(r"\s+", " ", raw).strip()


def fold(text: str) -> str:
    """minúsculas sin tildes ni diacríticos, para comparar de forma robusta."""
    norm = unicodedata.normalize("NFKD", text or "")
    norm = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", norm).lower().strip()


# Frases donde "práctica" no significa práctica profesional / pasantía.
_NOISE_PATTERNS = [
    r"\b(?:mejores|buenas|malas|optimas|adecuadas|seguras|sostenibles|responsables|correctas)\s+practicas\b",
    r"\bpracticas?\s+(?:de\s+)?(?:gobierno|calidad|seguridad|bos|operacionales|ambientales|sostenibles|eticas|responsables|contables|tributarias|comerciales|de\s+mercado|agricolas|mineras)\b",
    r"\b(?:experiencia|formacion|conocimientos?|aplicacion|ejercicio|actividad(?:es)?|trabajo|entrenamiento|clases?|cursos?|talleres?|charlas?|seminarios?|jornadas?|herramientas?|consejos?|ejemplos?|casos?|soluciones?|aspectos?|guias?|enfoque|componente|parte|destrezas?|habilidades?|capacidades?|competencias?)\s+practic[oa]s?\b",
    r"\b(?:llevar|lleve|pasar|poner en|en|a|desde)\s+la\s+practica\b",
    r"\bpractic[oa]s?\s+(?:docentes?|pedagogic[oa]s?|profesional\s+docente)\b",
    r"\bteoric[oa]s?\s+(?:y\s+)?practic[oa]s?\b",
    r"\bteorico[- ]practic[oa]s?\b",
    r"\bformacion\s+teorica\s+(?:y|o)\s+practica\b",
    r"\b(?:con|de)\s+practica\s+(?:en|para)\b",  # "práctica en terreno" genérica
]
_NOISE_RE = re.compile("|".join(_NOISE_PATTERNS))


def strip_practice_noise(folded: str) -> str:
    return _NOISE_RE.sub(" ", folded)


PRACTICE_STRONG_RE = re.compile(
    r"(?:"
    r"practicas?\s+(?:profesionales?|pagadas?|tecnicas?|de\s+verano|de\s+invierno|y\s+memorias?|20\d\d)"
    r"|(?:programa|convocatoria|proceso|convocatorias)\s+(?:de|a)\s+practicas?"
    r"|practicantes?"
    r"|memoristas?"
    r"|memorias?\s+de\s+titulo"
    r"|memorias?\s+(?:y\s+practicas?|20\d\d)"
    r"|practicas?\s+para\s+estudiantes?"
    r")"
)
PRACTICE_GENERIC_RE = re.compile(r"\bpractic|\bmemorist|\bmemorias?\s+de\s+titulo")

ENTRY_RE = re.compile(
    r"\b(?:"
    r"aprendiz|aprendices"
    r"|aprendizaje\s+profesional"
    r"|trainee|trainees"
    r"|programa\s+de\s+(?:graduados?|jovenes\s+profesionales|trainees?|aprendices?)"
    r"|graduados?"
    r"|jovenes\s+profesionales"
    r"|sin\s+experiencia(?:\s+(?:previa|laboral|en\s+mineria))?"
    r"|no\s+requiere\s+experiencia"
    r"|no\s+se\s+(?:necesita|requiere)\s+experiencia"
    r"|experiencia\s+no\s+(?:es\s+)?(?:requerida|excluyente)"
    r"|primer\s+empleo"
    r"|recien\s+(?:egresad|titulad)\w*"
    r"|entry[ -]?level"
    r"|egresados?\s+de\s+ingenieria|titulados?\s+de\s+ingenieria"
    r"|programa\s+de\s+formacion(?:\s+de\s+aprendices)?"
    r"|formacion\s+de\s+aprendices"
    r")\b"
)

MINING_CAREER_RE = re.compile(
    r"(?:"
    r"ingenier(?:o|a|os|as|ia)\s+(?:(?:civil(?:es)?\s+)?(?:de\s+|en\s+)?minas|de\s+ejecucion\s+en\s+minas|de\s+ejecucion\s+minera)"
    r"|ing\.?\s*(?:civil\s+)?(?:de\s+|en\s+)?minas"
    r"|ingenieria\s+civil\s+(?:en|de)\s+(?:[a-z/]+\s*(?:,\s*|y\s+|o\s+|e\s+)){0,6}minas\b"
    r"|mencion\s+(?:en\s+)?minas"
    r"|ejecucion\s+en\s+minas"
    r")"
)

# "carreras vinculadas a la minería" (Codelco, etc.) o listas de carreras donde aparece "minas"
GENERIC_MINING_CAREERS_RE = re.compile(
    r"(?:carreras?\s+(?:vinculadas?|afines?|relacionadas?)[^.]{0,80}mineria"
    r"|(?:ingenieria|ingenierias|especialidades|carreras?|civiles?)\b[^.]{0,90}\bminas\b)"
)

MINING_CONTEXT_RE = re.compile(
    r"\b(?:mineria|miner[oa]s?|mineral(?:es)?|faenas?|cobre|litio|oro|plata|hierro|yodo|salitre|"
    r"relaves?|rajo|lixiviacion|fundicion|metalurg\w*|sernageomin|enami|codelco|collahuasi|"
    r"escondida|pelambres|centinela|zaldivar|antucoya|teck|kinross|anglo\s*american|lundin|"
    r"sqm|albemarle|capstone|gold\s*fields|cmp|komatsu|ausenco|glencore|altonorte|bhp|amsa|"
    r"quebrada\s+blanca|mantoverde|caserones|candelaria|salares\s+norte|sierra\s+gorda)\b"
)

OPENING_RE = re.compile(
    r"\b(?:abre|abren|abrio|abrieron|abierta|abiertas|abierto|abiertos|busca|buscan|buscando|"
    r"busquedas?|postula\w*|convocatori\w*|convocan|convocan|recluta\w*|lanza\w*|activa\w*|"
    r"ofrece\w*|vacantes?|cupos?|plazo|cierre|cierran|inscripcion|inscripciones|disponibles?|"
    r"hasta\s+el|recibe\s+postulaciones)\b"
)

NEWS_ONLY_RE = re.compile(
    r"\b(?:incorpora\w*|recibi[oó]|recibe|inicia\w*|inici[oó]|forma\s+a|forman\s+a|capacita\s+a|"
    r"integra\s+a|suma\s+a|celebra\w*|recorren|visitan|concluye\w*|egresan|se\s+suman|"
    r"recibieron|ingresan|ingresaron|festejan)\b"
)

NOISE_NOTICE = "nota informativa (no es convocatoria abierta)"


def _snippet(text: str, match: re.Match, radius: int = 110) -> str:
    start = max(0, match.start() - radius)
    end = min(len(text), match.end() + radius)
    return text[start:end].strip()


def deterministic_decision(post: Dict[str, Any]) -> Dict[str, Any]:
    """Clasificación sin LLM. Devuelve dict con relevante, tipo, resumen, motivo."""
    title = post["title"]
    excerpt = post["excerpt"]
    text = post["text"]
    f_text = fold(text)
    f_head = fold(title + " . " + excerpt)
    f_title = fold(title)

    clean_text = strip_practice_noise(f_text)
    clean_head = strip_practice_noise(f_head)
    clean_title = strip_practice_noise(f_title)

    head_practice = bool(PRACTICE_GENERIC_RE.search(clean_head))
    text_practice = bool(PRACTICE_STRONG_RE.search(clean_text))
    practice_signal = head_practice or text_practice
    entry_signal = bool(ENTRY_RE.search(clean_head))
    career = bool(MINING_CAREER_RE.search(f_text))
    generic_careers = bool(GENERIC_MINING_CAREERS_RE.search(f_text))
    mining_context = bool(MINING_CONTEXT_RE.search(f_text))

    out = {
        "relevante": False,
        "tipo": "ninguno",
        "resumen": "",
        "motivo": "",
        "prefilter": False,
        "signals": {
            "practice": practice_signal,
            "entry": entry_signal,
            "career": career,
            "generic_careers": generic_careers,
            "mining": mining_context,
        },
    }

    if not (practice_signal or entry_signal):
        out["motivo"] = "sin señal de práctica ni de aprendiz/trainee/sin experiencia"
        return out
    if not mining_context:
        out["motivo"] = "sin contexto minero"
        return out
    out["prefilter"] = True

    news_only = bool(NEWS_ONLY_RE.search(clean_title)) and not bool(OPENING_RE.search(clean_title))
    if news_only:
        out["motivo"] = NOISE_NOTICE
        return out

    # La convocatoria debe anunciarse en el título o extracto (no solo en el cuerpo,
    # donde "buscar" o "práctica" suelen aparecer en artículos y notas informativas).
    opening = bool(OPENING_RE.search(clean_head))

    if practice_signal and (career or generic_careers) and opening:
        out.update(relevante=True, tipo="practica", motivo="práctica/memoria + carrera de minas")
        return out
    if entry_signal and mining_context and opening:
        out.update(relevante=True, tipo="aprendiz", motivo="aprendiz/trainee/sin experiencia en minería")
        return out

    if not opening:
        out["motivo"] = "parece noticia o artículo sin convocatoria abierta"
    elif practice_signal and not (career or generic_careers):
        out["motivo"] = "práctica/memoria sin mención a ingeniería en minas"
    else:
        out["motivo"] = "no cumple criterios"
    return out


# --------------------------------------------------------------------------
# Clasificación opcional con Gemini
# --------------------------------------------------------------------------

GEMINI_PROMPT = """Eres un filtro para un estudiante/egresado de Ingeniería Civil en Minas en Chile.
Recibirás una publicación de la sección Empleabilidad de Chile País Minero (sitio de noticias mineras).

Decide si es una OPORTUNIDAD ABIERTA relevante para ese perfil, de uno de estos tipos:

1. "practica": convocatoria de práctica profesional, práctica, práctica pagada, práctica de verano/invierno,
   memoria de título, practicantes o memoristas, dirigida a estudiantes de ingeniería civil en minas
   (o carreras de ingeniería en minas / ingeniería civil con mención minas, o carreras de ingeniería
   claramente vinculadas a la minería en una empresa minera).
2. "aprendiz": convocatoria de trabajo como aprendiz, programa de aprendices, trainee, programa de graduados,
   jóvenes profesionales o puesto inicial "sin experiencia" en una empresa minera o proveedora minera.
   Aquí SÍ cuentan aunque no pidan ingeniería (ej.: aprendiz operador, trainee mantención, aprendiz de planta).

Marca relevante=false si:
- Es una noticia sobre personas que YA ingresaron, ya fueron seleccionadas, ya terminaron su práctica o
  ya se capacitaron ("incorpora a X aprendices", "recibe nueva generación", "inicia entrenamiento"),
  en vez de una convocatoria/postulación abierta.
- Es una guía, artículo de opinión, ranking, resumen de noticias sin convocatoria vigente propia,
  o una oferta para profesionales con experiencia.
- Es una práctica en carreras ajenas a minería/ingeniería (marketing, comunicaciones, logística,
  recursos humanos, prevención de riesgos, etc.) sin relación con ingeniería en minas.
- Es un puesto de supervisión/jefatura (ej.: "supervisor de prácticas operacionales"), no una práctica.
- No hay información suficiente de que sea una oportunidad abierta y atingente.

Responde SOLO un objeto JSON válido, sin markdown, con esta forma:
{"relevante": true|false, "tipo": "practica"|"aprendiz"|"ninguno",
 "resumen": "máximo 2 frases en español: empresa, programa/cargo, requisito clave y plazo de postulación si aparece",
 "motivo": "breve justificación"}
Si relevant=false, usa tipo "ninguno" y resumen ""."""


def _parse_json_object(raw: str) -> Optional[Dict[str, Any]]:
    raw = (raw or "").strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.S | re.I).strip()
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    i, j = raw.find("{"), raw.rfind("}")
    if i != -1 and j > i:
        try:
            obj = json.loads(raw[i : j + 1])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def gemini_decision(post: Dict[str, Any], api_key: str, model: str) -> Optional[Dict[str, Any]]:
    """Clasifica y resume con Gemini. Devuelve None si falla (se usará el fallback)."""
    try:
        from google import genai
        from google.genai import types
    except Exception as exc:  # librería no instalada
        log(f"Gemini no disponible (import): {exc}")
        return None
    try:
        client = genai.Client(api_key=api_key)
        body = post["text"][:8000]
        user_msg = (
            f"Título: {post['title']}\n"
            f"Fecha de publicación: {post['date_local']}\n"
            f"Enlace: {post['link']}\n"
            f"Texto: {body}"
        )
        resp = client.models.generate_content(
            model=model,
            contents=user_msg,
            config=types.GenerateContentConfig(
                system_instruction=GEMINI_PROMPT,
                temperature=0,
                response_mime_type="application/json",
            ),
        )
        obj = _parse_json_object(getattr(resp, "text", "") or "")
        if not obj:
            log("Gemini devolvió una respuesta no parseable; uso reglas deterministas")
            return None
        tipo = str(obj.get("tipo") or "ninguno").lower()
        if tipo not in ("practica", "aprendiz", "ninguno"):
            tipo = "ninguno"
        relevante = bool(obj.get("relevante")) and tipo != "ninguno"
        return {
            "relevante": relevante,
            "tipo": tipo if relevante else "ninguno",
            "resumen": str(obj.get("resumen") or "").strip()[:600],
            "motivo": str(obj.get("motivo") or "").strip()[:300],
        }
    except Exception as exc:
        log(f"Gemini falló ({type(exc).__name__}: {str(exc)[:200]}); uso reglas deterministas")
        return None


# --------------------------------------------------------------------------
# HTTP: WordPress
# --------------------------------------------------------------------------

def build_session() -> requests.Session:
    sess = requests.Session()
    retry = Retry(
        total=3,
        connect=3,
        read=3,
        status=3,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(max_retries=retry)
    sess.mount("https://", adapter)
    sess.mount("http://", adapter)
    sess.headers.update(
        {
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "es-CL,es;q=0.9,en;q=0.8",
            "User-Agent": USER_AGENT,
        }
    )
    return sess


class WPError(RuntimeError):
    pass


def wp_get(sess: requests.Session, path: str, params: Dict[str, Any]) -> requests.Response:
    url = f"{WP_BASE_URL}{path}"
    try:
        resp = sess.get(url, params=params, timeout=30)
    except requests.RequestException as exc:
        raise WPError(f"Error de red en {url}: {exc}") from exc
    if resp.status_code >= 400:
        raise WPError(f"HTTP {resp.status_code} en {url}: {resp.text[:200]}")
    return resp


def get_category_id(sess: requests.Session, slug: str) -> int:
    resp = wp_get(
        sess,
        "/wp-json/wp/v2/categories",
        {"slug": slug, "_fields": "id,slug,name,count"},
    )
    data = resp.json()
    if not data:
        raise WPError(f"No existe la categoría '{slug}'")
    return int(data[0]["id"])


def fetch_recent_posts(
    sess: requests.Session, category_id: int, seen_ids: set[int], max_pages: int = MAX_PAGES
) -> Tuple[List[Dict[str, Any]], bool]:
    """Devuelve publicaciones nuevas (más recientes primero) hasta encontrar una ya vista.

    También devuelve reached_end=True si se agotó la lista antes de encontrar una vista.
    """
    unseen: List[Dict[str, Any]] = []
    reached_end = True
    fields = "id,date,date_gmt,link,title,excerpt,categories,content"
    for page in range(1, max_pages + 1):
        resp = wp_get(
            sess,
            "/wp-json/wp/v2/posts",
            {
                "categories": category_id,
                "per_page": PER_PAGE,
                "page": page,
                "orderby": "date",
                "order": "desc",
                "_fields": fields,
            },
        )
        batch = resp.json()
        if not isinstance(batch, list) or not batch:
            break
        found_seen = False
        for raw in batch:
            pid = int(raw.get("id"))
            if pid in seen_ids:
                found_seen = True
                break
            unseen.append(raw)
        if found_seen:
            reached_end = False
            break
        if len(batch) < PER_PAGE:
            break
    return unseen, reached_end


def normalize_post(raw: Dict[str, Any]) -> Dict[str, Any]:
    title = clean_html(raw.get("title", {}).get("rendered", ""))
    excerpt = clean_html(raw.get("excerpt", {}).get("rendered", ""))
    content = clean_html(raw.get("content", {}).get("rendered", ""))
    text = " ".join([title, excerpt, content]).strip()
    date_gmt = (raw.get("date_gmt") or raw.get("date") or "").strip()
    date_local = (raw.get("date") or date_gmt).strip()
    return {
        "id": int(raw.get("id")),
        "title": title,
        "excerpt": excerpt,
        "content": content,
        "text": text,
        "date_local": date_local,
        "date_gmt": date_gmt,
        "link": raw.get("link", ""),
        "categories": raw.get("categories") or [],
    }


def parse_gmt(value: str) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


# --------------------------------------------------------------------------
# Telegram
# --------------------------------------------------------------------------

TG_API = "https://api.telegram.org/bot{token}/{method}"
TYPE_LABEL = {
    "practica": "🎓 Práctica profesional / memoria",
    "aprendiz": "🧑‍🏭 Aprendiz / trainee / sin experiencia",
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
                return data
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
        data = tg_call(token, "getUpdates", {"timeout": 0, "allowed_updates": ["message", "edited_message", "channel_post"]}, timeout=20)
    except TelegramError as exc:
        log(f"No se pudo consultar getUpdates: {exc}")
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


def format_alert(post: Dict[str, Any], decision: Dict[str, Any]) -> str:
    tipo = decision.get("tipo", "practica")
    etiqueta = TYPE_LABEL.get(tipo, "Oportunidad")
    resumen = (decision.get("resumen") or post.get("excerpt") or "").strip()
    if len(resumen) > 500:
        resumen = resumen[:497].rstrip() + "…"
    fecha = post.get("date_local", "")[:16].replace("T", " ")
    lines = [
        "🚨 <b>Nueva oportunidad en Empleabilidad</b>",
        f"{etiqueta}",
        "",
        f"📌 <b>{html.escape(post['title'])}</b>",
        f"🗓️ {html.escape(fecha)} hrs",
    ]
    if resumen:
        lines.append(f"📝 {html.escape(resumen)}")
    lines.append(f"🔗 {html.escape(post['link'])}")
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


# --------------------------------------------------------------------------
# Estado
# --------------------------------------------------------------------------

def load_state(path: Path) -> Tuple[Dict[str, Any], bool]:
    """Devuelve (estado, existía)."""
    if not path.exists():
        return {"version": 1, "seen": {}, "startup_notified": False}, False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("estado inválido")
        data.setdefault("seen", {})
        if not isinstance(data["seen"], dict):
            data["seen"] = {}
        data.setdefault("startup_notified", True)
        return data, True
    except Exception as exc:
        log(f"Estado ilegible en {path} ({exc}); se reinicia")
        return {"version": 1, "seen": {}, "startup_notified": False}, False


def save_state(path: Path, state: Dict[str, Any]) -> None:
    # podar los más antiguos
    seen: Dict[str, str] = state.get("seen", {})
    if len(seen) > KEEP_SEEN:
        ordered = sorted(seen.items(), key=lambda kv: kv[1] or "", reverse=True)[:KEEP_SEEN]
        state["seen"] = dict(ordered)
    state["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


# --------------------------------------------------------------------------
# Flujo principal
# --------------------------------------------------------------------------

def process(args: argparse.Namespace) -> int:
    token = os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN") or ""
    chat_id = os.getenv("TELEGRAM_CHAT_ID") or ""
    gemini_key = os.getenv("GEMINI_API_KEY") or ""
    gemini_model = os.getenv("GEMINI_MODEL") or "gemini-2.5-flash"
    state_path = Path(os.getenv("STATE_FILE", str(DEFAULT_STATE_FILE)))

    # --- modos auxiliares -------------------------------------------------
    if args.chat_id:
        if not token:
            log("Falta TELEGRAM_BOT_TOKEN")
            return 2
        log("Esperando un mensaje para el bot (envía /start o cualquier texto al bot en Telegram)...")
        deadline = time.time() + (args.wait or 120)
        while True:
            info = detect_chat_id(token)
            if info:
                print(f"TELEGRAM_CHAT_ID={info['id']}")
                print(f"Chat: {info['name']} ({info['type']}) {('@' + info['username']) if info['username'] else ''}")
                return 0
            if time.time() >= deadline:
                log("No llegó ningún mensaje al bot. Escríbele primero y vuelve a intentar.")
                return 1
            time.sleep(3)

    if args.test:
        if not token:
            log("Falta TELEGRAM_BOT_TOKEN; no se puede enviar la prueba")
            return 2
        if not chat_id:
            info = detect_chat_id(token)
            if info:
                chat_id = info["id"]
                log(f"TELEGRAM_CHAT_ID detectado automáticamente: {chat_id} ({info['name']})")
        if not chat_id:
            log("Falta TELEGRAM_CHAT_ID y no hay mensajes recientes al bot para detectarlo.")
            log("Envíale /start al bot en Telegram y vuelve a ejecutar, o define TELEGRAM_CHAT_ID.")
            return 1
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        ok_text = (
            "✅ <b>Prueba del monitor Chile País Minero</b>\n\n"
            "Si recibes este mensaje, las alertas de prácticas y trabajos de aprendiz "
            "llegarán a este chat.\n"
            f"🕒 {now}"
        )
        try:
            send_telegram_message(token, chat_id, ok_text)
            log(f"Mensaje de prueba enviado a {chat_id}")
            return 0
        except TelegramError as exc:
            log(f"No se pudo enviar la prueba: {exc}")
            return 1

    # --- revisión normal --------------------------------------------------
    dry_run = bool(args.dry_run)
    state, existed = load_state(state_path)
    seen: Dict[str, str] = state["seen"]
    seen_ids = {int(k) for k in seen.keys() if str(k).isdigit()}
    first_run = not existed or not seen_ids

    if dry_run:
        log("MODO DRY-RUN: no se envían mensajes ni se guarda estado")
    log(f"Consultando categoría '{CATEGORY_SLUG}' en {WP_BASE_URL} ...")
    sess = build_session()
    try:
        category_id = get_category_id(sess, CATEGORY_SLUG)
        unseen_raw, _ = fetch_recent_posts(sess, category_id, seen_ids)
    except WPError as exc:
        log(f"ERROR consultando el portal: {exc}")
        return 1

    unseen = [normalize_post(p) for p in unseen_raw]
    unseen.sort(key=lambda p: p["date_gmt"])  # más antiguas primero
    log(f"Categoría id={category_id}; publicaciones nuevas detectadas: {len(unseen)}")

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=FIRST_RUN_ALERT_DAYS)

    if args.reseed:
        for post in unseen:
            seen[str(post["id"])] = post["date_gmt"]
        state["startup_notified"] = True
        if not dry_run:
            save_state(state_path, state)
        log(f"Re-seed: {len(unseen)} publicaciones marcadas como vistas (sin alertas)")
        return 0

    sent = 0
    skipped_old_first_run = 0
    changed = False

    for post in unseen:
        decision = deterministic_decision(post)

        if first_run:
            dt = parse_gmt(post["date_gmt"])
            if dt is None or dt < cutoff:
                # En el primer run no alertamos por publicaciones antiguas.
                seen[str(post["id"])] = post["date_gmt"]
                changed = True
                skipped_old_first_run += 1
                continue

        if not decision["prefilter"]:
            log(f"· [{post['id']}] sin coincidencia: {post['title']} ({decision['motivo']})")
            seen[str(post["id"])] = post["date_gmt"]
            changed = True
            continue

        # Candidato: clasificar con Gemini (si hay clave) o con reglas deterministas.
        final = None
        if gemini_key and not args.no_gemini:
            gem = gemini_decision(post, gemini_key, gemini_model)
            if gem is not None:
                final = gem
        if final is None:
            final = {
                "relevante": decision["relevante"],
                "tipo": decision["tipo"],
                "resumen": post["excerpt"][:400],
                "motivo": decision["motivo"],
            }
        log(
            f"· [{post['id']}] {'MATCH' if final['relevante'] else 'no'} "
            f"tipo={final.get('tipo')} | {post['title']} | {final.get('motivo')}"
        )

        if not final["relevante"]:
            seen[str(post["id"])] = post["date_gmt"]
            changed = True
            continue

        # Es relevante
        if not final.get("resumen"):
            final["resumen"] = post["excerpt"][:400]
        message = format_alert(post, final)

        if dry_run:
            print("\n--- ALERTA (dry-run) ---")
            print(message)
            print("--- fin alerta ---\n")
            sent += 1
            continue

        if not token:
            log("Falta TELEGRAM_BOT_TOKEN; no se envía la alerta (se reintentará en la próxima corrida)")
            continue
        if not chat_id:
            info = detect_chat_id(token)
            if info:
                chat_id = info["id"]
                log(f"TELEGRAM_CHAT_ID detectado automáticamente: {chat_id} ({info['name']})")
        if not chat_id:
            log("Falta TELEGRAM_CHAT_ID; no se envía la alerta (se reintentará en la próxima corrida)")
            continue
        try:
            send_telegram_message(token, chat_id, message)
            log(f"Alerta enviada a Telegram: {post['title']}")
            sent += 1
            seen[str(post["id"])] = post["date_gmt"]
            changed = True
        except TelegramError as exc:
            log(f"No se pudo enviar la alerta de '{post['title']}': {exc} (se reintentará)")

    # Mensaje de bienvenida en el primer run con envío real
    if not dry_run and not args.no_start and token and chat_id:
        if first_run and not state.get("startup_notified"):
            try:
                send_telegram_message(
                    token,
                    chat_id,
                    "🟢 <b>Monitor de Empleabilidad activo</b>\n\n"
                    "Revisaré cada hora la sección Empleabilidad de Chile País Minero y te avisaré "
                    "cuando publiquen prácticas para ingeniería en minas o trabajos de aprendiz/trainee "
                    "sin experiencia.\n"
                    f"⚠️ Revisión inicial: solo se alertan publicaciones de los últimos {FIRST_RUN_ALERT_DAYS} días.",
                )
                state["startup_notified"] = True
                changed = True
                log("Mensaje de bienvenida enviado a Telegram")
            except TelegramError as exc:
                log(f"No se pudo enviar el mensaje de bienvenida: {exc}")

    if not dry_run and changed:
        save_state(state_path, state)
        log(f"Estado guardado en {state_path}")

    log(
        f"Listo. Nuevas revisadas: {len(unseen)} | alertas enviadas: {sent} | "
        f"antiguas omitidas en primer run: {skipped_old_first_run}"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Monitor de Empleabilidad de Chile País Minero → Telegram")
    p.add_argument("--dry-run", action="store_true", help="no envía alertas ni guarda estado")
    p.add_argument("--test", action="store_true", help="envía un mensaje de prueba a Telegram")
    p.add_argument("--chat-id", action="store_true", help="detecta el chat_id a partir de mensajes al bot")
    p.add_argument("--wait", type=int, default=120, help="segundos de espera para --chat-id (def. 120)")
    p.add_argument("--reseed", action="store_true", help="marca lo publicado como visto sin alertar")
    p.add_argument("--no-gemini", action="store_true", help="no usar Gemini aunque haya GEMINI_API_KEY")
    p.add_argument("--no-start", action="store_true", help="no enviar el mensaje de bienvenida del primer run")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows
    except Exception:
        pass
    args = build_parser().parse_args(argv)
    try:
        return process(args)
    except KeyboardInterrupt:
        log("Interrumpido")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
