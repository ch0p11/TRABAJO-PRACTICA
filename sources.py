"""Fuentes de oportunidades laborales para el monitor.

Cada fuente expone ``fetch(sess, known_ids, config)`` y devuelve una lista de
avisos normalizados (solo los que no estaban en ``known_ids``). Un fallo en una
fuente lanza ``SourceError`` y el monitor lo aísla para seguir con las demás.

Todas las fuentes son públicas y no requieren login. Se privilegian APIs/JSON y
páginas HTML simples; si un sitio cambia o bloquea, esa fuente falla sola.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import sys
import time
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

DEFAULT_TIMEOUT = 25


class SourceError(RuntimeError):
    """Error controlado de una fuente (red, HTTP, formato inesperado)."""


def log(msg: str) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
    print(f"[{stamp}] {msg}", flush=True)


# --------------------------------------------------------------------------
# Texto y fechas
# --------------------------------------------------------------------------

def clean_html(raw: Any) -> str:
    if raw is None:
        return ""
    raw = str(raw)
    raw = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    raw = re.sub(r"<br\s*/?>|</p>|</li>|</div>", " ", raw, flags=re.I)
    raw = re.sub(r"<[^>]+>", " ", raw)
    raw = html.unescape(raw)
    return re.sub(r"\s+", " ", raw).strip()


def fold(text: Any) -> str:
    norm = unicodedata.normalize("NFKD", str(text or ""))
    norm = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", norm).lower().strip()


def slugify(text: Any) -> str:
    s = fold(text)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return re.sub(r"-{2,}", "-", s)


def _chile_tz():
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo("America/Santiago")
    except Exception:
        # Chile continental: UTC-4 en invierno, UTC-3 en verano. Basta un
        # desfase aproximado para ordenar y mostrar fechas.
        return timezone(timedelta(hours=-3))


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def _fields_from_local(dt: datetime) -> Tuple[str, str]:
    """Convierte una fecha/hora local chilena (naive) a (local, UTC)."""
    if dt.tzinfo is None:
        aware = dt.replace(tzinfo=_chile_tz())
    else:
        aware = dt
    return aware.strftime("%Y-%m-%d %H:%M"), _iso_utc(aware)


def _fields_from_iso(value: str) -> Tuple[str, str]:
    """Convierte un ISO 8601 (con o sin offset) a (hora local Chile, UTC)."""
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except Exception:
        return _now_fields()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    utc = dt.astimezone(timezone.utc)
    local = utc.astimezone(_chile_tz())
    return local.strftime("%Y-%m-%d %H:%M"), utc.strftime("%Y-%m-%dT%H:%M:%S")


def _now_fields() -> Tuple[str, str]:
    now = _now_utc()
    local = now.astimezone(_chile_tz())
    return local.strftime("%Y-%m-%d %H:%M"), now.strftime("%Y-%m-%dT%H:%M:%S")


def _parse_datetime_flexible(value: Any) -> Optional[datetime]:
    """Parsea fechas usuales de portales chilenos; devuelve datetime naive local."""
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    if re.match(r"^\d{4}-\d{2}-\d{2}T", s):
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if dt.tzinfo is not None:
                dt = dt.astimezone(_chile_tz()).replace(tzinfo=None)
            return dt
        except ValueError:
            pass
    # Fecha larga en español: "29 de Diciembre de 2026" (Chiletrabajos).
    m_es = re.search(r"(\d{1,2})\s+de\s+([A-Za-záéíóúñ]+)\s+(?:de|del?)\s+(\d{4})", s, re.I)
    if m_es:
        meses_es = {
            "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
            "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
            "noviembre": 11, "diciembre": 12,
        }
        mes = meses_es.get(fold(m_es.group(2)))
        if mes:
            try:
                return datetime(int(m_es.group(3)), mes, int(m_es.group(1)))
            except ValueError:
                pass
    # Formatos con día primero (dd-mm-yyyy / dd/mm/yyyy)
    for fmt in (
        "%d-%m-%Y %H:%M:%S",
        "%d-%m-%Y %H:%M",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _date_only_fields(value: str) -> Tuple[str, str]:
    """Para fechas sin hora (YYYY-MM-DD), devuelve (fecha, fechaT00:00:00)."""
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", str(value or "").strip())
    if not m:
        return _now_fields()
    date = m.group(1)
    return date, f"{date}T00:00:00"


def _parse_relative_date(text: Any) -> Optional[datetime]:
    """Interpreta 'Hace 39 minutos', 'Hace 2 días', etc. Devuelve UTC aware."""
    s = fold(text)
    if not s:
        return None
    m = re.search(r"hace\s+(\d+)\s*(minuto|min|hora|dia|semana|mes)", s)
    if not m:
        if "hoy" in s or "recien" in s or "ahora" in s:
            return _now_utc()
        return None
    n = int(m.group(1))
    unit = m.group(2)
    if unit.startswith("min"):
        delta = timedelta(minutes=n)
    elif unit.startswith("hora"):
        delta = timedelta(hours=n)
    elif unit.startswith("dia"):
        delta = timedelta(days=n)
    elif unit.startswith("semana"):
        delta = timedelta(weeks=n)
    else:
        delta = timedelta(days=30 * n)
    return _now_utc() - delta


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------

def build_http_session(retries: int = 2, retry_403: bool = False) -> requests.Session:
    sess = requests.Session()
    statuses = (408, 429, 500, 502, 503, 504)
    if retry_403:
        statuses = statuses + (403,)
    retry = Retry(
        total=retries,
        connect=retries,
        read=retries,
        status=retries,
        backoff_factor=0.8,
        status_forcelist=statuses,
        allowed_methods=frozenset(["GET", "HEAD", "POST"]),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    sess.mount("https://", adapter)
    sess.mount("http://", adapter)
    sess.headers.update(
        {
            "User-Agent": USER_AGENT,
            "Accept-Language": "es-CL,es;q=0.9,en;q=0.6",
            "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        }
    )
    return sess


def _get(sess: requests.Session, url: str, *, timeout: int = DEFAULT_TIMEOUT, **kwargs: Any) -> requests.Response:
    try:
        return sess.get(url, timeout=timeout, **kwargs)
    except requests.RequestException as exc:
        raise SourceError(f"error de red en {url}: {exc}") from exc


def _check_json_response(resp: requests.Response, label: str) -> Any:
    if resp.status_code >= 400:
        raise SourceError(f"HTTP {resp.status_code} en {label}: {clean_html(resp.text)[:160]}")
    try:
        return resp.json()
    except ValueError as exc:
        raise SourceError(f"respuesta no JSON en {label}") from exc


# --------------------------------------------------------------------------
# Normalización común
# --------------------------------------------------------------------------

def make_item(
    *,
    source_id: str,
    source_name: str,
    item_id: Any,
    title: Any,
    link: Any,
    date_local: str,
    date_gmt: str,
    company: Any = "",
    location: Any = "",
    excerpt: Any = "",
    content: Any = "",
    origin: str = "",
    is_listing: bool = True,
    extra_text: str = "",
    published_text: str = "",
) -> Dict[str, Any]:
    title_s = clean_html(title)
    company_s = clean_html(company)
    location_s = clean_html(location)
    content_s = clean_html(content)
    excerpt_s = clean_html(excerpt)
    if not excerpt_s and content_s:
        excerpt_s = content_s[:500]
    if not date_local:
        date_local, date_gmt = _now_fields()
    parts = [title_s, company_s, location_s]
    if content_s:
        # Evitar duplicar el extracto cuando es el inicio del contenido.
        ex_core = excerpt_s[:200]
        if excerpt_s and not (excerpt_s in content_s or (ex_core and content_s.startswith(ex_core))):
            parts.append(excerpt_s)
        parts.append(content_s)
    else:
        parts.append(excerpt_s)
    parts.append(extra_text)
    text = " ".join(part for part in parts if part)
    text = re.sub(r"\s+", " ", text).strip()
    return {
        "id": str(item_id),
        "source_id": source_id,
        "source_name": source_name,
        "title": title_s,
        "company": company_s,
        "location": location_s,
        "excerpt": excerpt_s,
        "content": content_s,
        "text": text,
        "date_local": date_local,
        "date_gmt": date_gmt or date_local,
        "link": str(link or "").strip(),
        "origin": origin,
        "is_listing": bool(is_listing),
        "published_text": published_text,
    }


_NON_CHILE_RE = re.compile(
    r"\b(?:australia|peru|argentina|brasil|brazil|bolivia|ecuador|colombia|mexico|"
    r"estados\s+unidos|united\s+states|usa|canada|espana|spain|sudafrica|south\s+africa|"
    r"china|india|perth|western\s+australia|sydney|melbourne|lima|buenos\s+aires|santiago\s+del\s+estero)\b"
)


def _is_foreign_location(location: Any) -> bool:
    folded = fold(location)
    if not folded:
        return False
    if re.search(r"\bchile\b", folded):
        # "Santiago del Estero" no es Chile, pero "Santiago, Chile" sí.
        return bool(re.search(r"peru|argentina|australia|bolivia|brasil|mexico|estados\s+unidos|canada|espana", folded))
    return bool(_NON_CHILE_RE.search(folded))


# --------------------------------------------------------------------------
# 1) Chile País Minero (WordPress REST)
# --------------------------------------------------------------------------

WP_POST_FIELDS = "id,date,date_gmt,link,title,excerpt,content"


_COMPANY_STOP_RE = re.compile(
    r"\b(?:practica|practicas|memoria|memorias|trainee|aprendiz|aprendices|practicante|practicantes|"
    r"estudiante|estudiantes|programa|ing|ingenier[oa]s?|operador(?:a|es)?|superintendenta?|jefe|jefa|"
    r"analista|tecnico|tecnica|auxiliar|asistente|ejecutiv[oa]|encargad[oa]|coordinador(?:a)?|"
    r"supervisor(?:a)?|gerente|bodega|bodeguer[oa]|vendedor(?:a)?|chofer|conductor|mantenedor|"
    r"electricista|mecanico|soldador|maestro|peon|ayudante|recepcionista|secretari[oa]|contador|"
    r"administrativ[oa]|profesional|senior|junior|turno)\b"
)


def _company_from_title(title: str) -> str:
    """En avisos tipo 'Finning Sudamérica – Memorias 2027' extrae la empresa."""
    m = re.match(r"^\s*(.{2,60}?)\s+[–—-]\s+(.+)$", str(title or ""))
    if not m:
        return ""
    prefix = m.group(1).strip()
    pf = fold(prefix)
    if not pf or _COMPANY_STOP_RE.search(pf) or len(pf.split()) > 6:
        return ""
    if re.search(r"[|/:]", prefix):
        return ""
    return prefix


def _normalize_wp_post(
    raw: Dict[str, Any],
    *,
    source_id: str,
    source_name: str,
    is_listing: bool,
    extract_company: bool = False,
) -> Optional[Dict[str, Any]]:
    try:
        item_id = raw.get("id")
        if item_id is None:
            return None
        title = clean_html((raw.get("title") or {}).get("rendered", ""))
        excerpt = clean_html((raw.get("excerpt") or {}).get("rendered", ""))
        content = clean_html((raw.get("content") or {}).get("rendered", ""))
        company = _company_from_title(title) if extract_company else ""
        date_gmt_raw = str(raw.get("date_gmt") or raw.get("date") or "").strip()
        date_local_raw = str(raw.get("date") or date_gmt_raw).strip().replace("T", " ")
        date_gmt = date_gmt_raw.replace(" ", "T")
        return make_item(
            source_id=source_id,
            source_name=source_name,
            item_id=item_id,
            title=title,
            link=raw.get("link", ""),
            date_local=date_local_raw,
            date_gmt=date_gmt,
            company=company,
            excerpt=excerpt,
            content=content,
            is_listing=is_listing,
        )
    except Exception:
        return None


def _wp_get_json(sess: requests.Session, url: str, params: Dict[str, Any], label: str) -> Any:
    resp = _get(sess, url, params=params, headers={"Accept": "application/json, text/plain, */*"})
    if resp.status_code >= 400:
        raise SourceError(
            f"HTTP {resp.status_code} en {label}: {clean_html(resp.text)[:180]}"
        )
    try:
        return resp.json()
    except ValueError as exc:
        raise SourceError(f"respuesta no JSON en {label}: {clean_html(resp.text)[:120]}") from exc


def fetch_chilepaisminero(
    sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]
) -> List[Dict[str, Any]]:
    base = str(config.get("cmp_base_url") or "https://chilepaisminero.com").rstrip("/")
    category_slug = str(config.get("cmp_category_slug") or "trabajo-y-capacitacion")
    fallback_id = int(config.get("cmp_category_id") or 100)

    category_id = fallback_id
    try:
        cats = _wp_get_json(
            sess,
            f"{base}/wp-json/wp/v2/categories",
            {"slug": category_slug, "_fields": "id,slug,name,count"},
            f"{base}/wp-json/wp/v2/categories",
        )
        if isinstance(cats, list) and cats:
            category_id = int(cats[0]["id"])
        else:
            log(f"Chile País Minero: categoría '{category_slug}' no encontrada; uso id {fallback_id}")
    except Exception as exc:
        log(f"Chile País Minero: fallo al consultar categoría ({exc}); uso id {fallback_id}")

    items: List[Dict[str, Any]] = []
    per_page = 50
    max_pages = 4
    for page in range(1, max_pages + 1):
        batch = _wp_get_json(
            sess,
            f"{base}/wp-json/wp/v2/posts",
            {
                "categories": category_id,
                "per_page": per_page,
                "page": page,
                "orderby": "date",
                "order": "desc",
                "_fields": WP_POST_FIELDS,
            },
            f"{base}/wp-json/wp/v2/posts (página {page})",
        )
        if not isinstance(batch, list) or not batch:
            break
        found_seen = False
        for raw in batch:
            item_id = str(raw.get("id", ""))
            if item_id in known_ids:
                found_seen = True
                break
            item = _normalize_wp_post(
                raw,
                source_id="chilepaisminero",
                source_name="Chile País Minero",
                is_listing=False,
            )
            if item:
                items.append(item)
        if found_seen or len(batch) < per_page:
            break
    return items


# --------------------------------------------------------------------------
# 2 y 3) Otros WordPress: ConTuTalento y Conecta CEIM
# --------------------------------------------------------------------------

def _fetch_wp_cpt(
    sess: requests.Session,
    *,
    base_url: str,
    rest_base: str,
    source_id: str,
    source_name: str,
    known_ids: Set[str],
    per_page: int = 50,
    max_pages: int = 3,
) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for page in range(1, max_pages + 1):
        batch = _wp_get_json(
            sess,
            f"{base_url.rstrip('/')}/wp-json/wp/v2/{rest_base}",
            {
                "per_page": per_page,
                "page": page,
                "orderby": "date",
                "order": "desc",
                "_fields": WP_POST_FIELDS,
            },
            f"{base_url}/wp-json/wp/v2/{rest_base} (página {page})",
        )
        if not isinstance(batch, list) or not batch:
            break
        found_seen = False
        for raw in batch:
            item_id = str(raw.get("id", ""))
            if item_id in known_ids:
                found_seen = True
                break
            item = _normalize_wp_post(
                raw,
                source_id=source_id,
                source_name=source_name,
                is_listing=True,
                extract_company=source_id in ("contutalento", "conectaceim"),
            )
            if item:
                items.append(item)
        if found_seen or len(batch) < per_page:
            break
    return items


def fetch_contutalento(
    sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]
) -> List[Dict[str, Any]]:
    return _fetch_wp_cpt(
        sess,
        base_url="https://contutalento.cl",
        rest_base="laboral",
        source_id="contutalento",
        source_name="ConTuTalento",
        known_ids=known_ids,
    )


def fetch_conectaceim(
    sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]
) -> List[Dict[str, Any]]:
    return _fetch_wp_cpt(
        sess,
        base_url="https://conecta.ceim.cl",
        rest_base="job-listings",
        source_id="conectaceim",
        source_name="Conecta CEIM",
        known_ids=known_ids,
    )


# --------------------------------------------------------------------------
# 4) Portal Minero (API pública con token embebido en la página)
# --------------------------------------------------------------------------

def fetch_portalminero(
    sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]
) -> List[Dict[str, Any]]:
    page_url = "https://www.portalminero.com/ofertas-laborales"
    resp = _get(sess, page_url)
    if resp.status_code >= 400:
        raise SourceError(f"HTTP {resp.status_code} en {page_url}")
    m_token = re.search(r"apiToken\s*[:=]\s*['\"]([^'\"]+)['\"]", resp.text)
    m_base = re.search(r"baseUrl\s*[:=]\s*['\"]([^'\"]+)['\"]", resp.text)
    if not m_token:
        raise SourceError("no se encontró apiToken en la página de Portal Minero")
    api_token = m_token.group(1)
    base_url = (m_base.group(1) if m_base else "https://rrhh.portalminero.com/api/v1").rstrip("/")

    api_resp = _get(
        sess,
        f"{base_url}/ofertas",
        params={"api_token": api_token},
        headers={"Accept": "application/json"},
    )
    data = _check_json_response(api_resp, f"{base_url}/ofertas")
    ofertas = data.get("data") if isinstance(data, dict) else data
    if not isinstance(ofertas, list):
        raise SourceError("respuesta inesperada de Portal Minero")

    items: List[Dict[str, Any]] = []
    for raw in ofertas:
        if not isinstance(raw, dict):
            continue
        item_id = str(raw.get("id") or "").strip()
        if not item_id or item_id in known_ids:
            continue
        pais = str(raw.get("pais") or "").strip()
        if fold(pais) not in ("chile", ""):
            continue
        if _is_foreign_location(raw.get("ciudad")):
            continue

        empresa = raw.get("empresa")
        if isinstance(empresa, dict):
            company = empresa.get("nombre") or empresa.get("name") or ""
        else:
            company = empresa or ""
        company = clean_html(company)
        location_parts = [raw.get("ciudad"), raw.get("pais")]
        location = ", ".join(str(x).strip() for x in location_parts if x and str(x).strip() not in ("None", "null"))

        extra_parts = [
            str(raw.get("profesion") or ""),
            str(raw.get("area_oferta") or ""),
            str(raw.get("tipo_contrato") or ""),
            str(raw.get("modalidad_trabajo") or ""),
        ]
        fecha_limite = str(raw.get("fecha_limite") or "").strip()
        if fecha_limite and fecha_limite.lower() not in ("none", "null"):
            extra_parts.append(f"Postulación hasta {fecha_limite}")
        extra_text = " ".join(x for x in extra_parts if x and x.lower() not in ("none", "null"))

        dt = _parse_datetime_flexible(raw.get("fecha_publicacion"))
        if dt is not None:
            date_local, date_gmt = _fields_from_local(dt)
        else:
            date_local, date_gmt = _now_fields()

        descripcion = clean_html(raw.get("descripcion"))
        excerpt = descripcion[:500]
        if fecha_limite and fecha_limite.lower() not in ("none", "null"):
            excerpt = (excerpt + f" · Postulación hasta {fecha_limite}").strip(" ·")

        items.append(
            make_item(
                source_id="portalminero",
                source_name="Portal Minero",
                item_id=item_id,
                title=raw.get("titulo"),
                link=f"https://www.portalminero.com/oferta-laboral/{item_id}",
                date_local=date_local,
                date_gmt=date_gmt,
                company=company,
                location=location,
                excerpt=excerpt,
                content=descripcion,
                extra_text=extra_text,
                is_listing=True,
            )
        )
    return items


# --------------------------------------------------------------------------
# 5) TrabajaEnMineria.cl (agregador JSON: Chiletrabajos + portales de empresas)
# --------------------------------------------------------------------------

def fetch_trabajaenmineria(
    sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]
) -> List[Dict[str, Any]]:
    url = "https://trabajaenmineria.cl/data/jobs.json"
    resp = _get(sess, url, timeout=35)
    data = _check_json_response(resp, url)
    jobs = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(jobs, list):
        raise SourceError("respuesta inesperada de TrabajaEnMineria")

    items: List[Dict[str, Any]] = []
    extras_by_id: Dict[str, str] = {}
    for raw in jobs:
        if not isinstance(raw, dict):
            continue
        title = clean_html(raw.get("title"))
        if not title:
            continue
        location = " ".join(
            clean_html(x) for x in [raw.get("location"), raw.get("region")] if clean_html(x)
        )
        if _is_foreign_location(location):
            continue
        link = str(raw.get("url") or "").strip()
        source_origin = clean_html(raw.get("source"))
        page = str(raw.get("page") or "").strip()
        if not link and page:
            link = "https://trabajaenmineria.cl" + (page if page.startswith("/") else "/" + page)
        raw_id = link or f"{source_origin}|{page}|{title}|{raw.get('company') or ''}"
        item_id = hashlib.sha1(raw_id.encode("utf-8", errors="replace")).hexdigest()[:20]
        if item_id in known_ids:
            continue

        date_raw = str(raw.get("date") or "").strip()
        if date_raw:
            date_local, date_gmt = _fields_from_iso(date_raw)
        else:
            date_local, date_gmt = _now_fields()

        descripcion = clean_html(raw.get("description"))
        salary = clean_html(raw.get("salary"))
        extra = f"Sueldo: {salary}" if salary else ""
        extras_by_id[item_id] = extra
        items.append(
            make_item(
                source_id="trabajaenmineria",
                source_name="TrabajaEnMineria",
                item_id=item_id,
                title=title,
                link=link or "https://trabajaenmineria.cl/",
                date_local=date_local,
                date_gmt=date_gmt,
                company=raw.get("company"),
                location=location,
                excerpt=descripcion[:500],
                content=descripcion,
                origin=source_origin,
                extra_text=extra,
                is_listing=True,
            )
        )

    # El jobs.json del agregador suele traer solo un extracto corto (p. ej.
    # Finning "Memorias 2027 Chile" sin la lista de carreras). Para avisos
    # candidatos se lee el JSON-LD JobPosting de la página original; si no hay
    # JSON-LD o falla la descarga, se conserva el item tal cual.
    enrich = bool(config.get("enrich", True))
    max_details = _detail_cap(
        config, "trabajaenmineria_max_details", "TRABAJAENMINERIA_MAX_DETAILS", 8
    )
    if enrich and max_details > 0 and items:
        candidate_indices = [
            idx
            for idx, it in enumerate(items)
            if _candidate_title_for_detail(it["title"])
            and str(it.get("link") or "").startswith("http")
            and str(it.get("link") or "").rstrip("/") != "https://trabajaenmineria.cl"
        ]
        candidate_indices.sort(
            key=lambda idx: 0
            if _mining_hint(items[idx]["title"], items[idx].get("company", ""))
            else 1
        )
        for idx in candidate_indices[:max_details]:
            it = items[idx]
            detail = _fetch_jobposting_detail(sess, it["link"])
            if not detail or not detail.get("description"):
                continue
            desc = detail["description"]
            company = it.get("company") or detail.get("company") or ""
            location = it.get("location") or detail.get("location") or ""
            items[idx] = make_item(
                source_id="trabajaenmineria",
                source_name="TrabajaEnMineria",
                item_id=it["id"],
                title=it["title"],
                link=it["link"],
                date_local=it["date_local"],
                date_gmt=it["date_gmt"],
                company=company,
                location=location,
                excerpt=desc[:500],
                content=desc,
                origin=it.get("origin", ""),
                extra_text=extras_by_id.get(it["id"], ""),
                is_listing=True,
            )
    return items


# --------------------------------------------------------------------------
# 6) Computrabajo Chile (HTML; detalle JSON-LD solo para candidatos nuevos)
# --------------------------------------------------------------------------

_ENTRY_LOCAL_RE = re.compile(
    r"trainee|aprendiz|aprendices|sin experiencia|graduad|primer empleo|"
    r"recien|junior|entry[ -]?level|graduate"
)
# Carrera minera explícita en el título (permite leer el detalle aunque haya
# palabras de otras áreas, p. ej. "Ingeniero de Permisos Junior (Ingeniero Civil en minas)").
_MINING_CAREER_LOCAL_RE = re.compile(
    r"ingenier\w*(?:\s*\([a-z]+\)|\s*/[a-z]+)?\s+(?:(?:civil(?:es)?|de\s+ejecucion)\s+)?"
    r"(?:de\s+|en\s+)?(?:minas|mineria)\b|\bmining\s+engineer\w*|\bmencion\s+(?:en\s+)?(?:minas|mineria)\b"
)
# Carreras/áreas ajenas a minería que nunca ameritan consultar el detalle
# (salvo que el título mencione explícitamente la carrera minera).
_NON_ENGINEERING_LOCAL_RE = re.compile(
    r"recursos?\s+humanos|rr\.?\s?hh|\bhr\b|contab|contador|auditor|finanz|administra|marketing|publicidad|"
    r"comercial|ventas?|vendedor|juridic|legal|abogad|derecho|psicolog|prevencion|seguridad|"
    r"guardia|vigilante|sostenibilidad|medio ambiente|ambiental|"
    r"analista de datos|analitica de datos|ciencia de datos|data analyst|business intelligence|big data|"
    r"formacion corporativa|liderazgo|capacitacion|desarrollo organizacional|"
    r"informatic|computacion|soporte ti|tecnologias de la informacion|diseno grafico|"
    r"gestion\s+documental|investigacion\s+de\s+mercado|transformacion\s+digital|"
    r"secretari|recepcion|call center|atencion al cliente|reclutamiento|seleccion|asistente|"
    r"comunicaciones|periodismo|cocin\w*|garzon\w*|barista|gastronom|nutricion|veterinar|"
    r"enfermer|kinesiolog|educacion|docencia|geolog|arquitectur|logistic|adquisiciones|"
    r"compras|abastecimiento|operador|mantenedor|mantencion|mantenimiento|tecnico|tecnica|"
    r"muestrero|chofer|conductor|repartidor|ayudante|auxiliar|aseo|bodega|"
    r"soldador|soldadura|albanil|gasfiter|carpinter|fresador|tornero|topograf|metalurg|"
    r"human resources|accounting|finance|marketing|sales|"
    r"legal|communications|geology|logistics|procurement|administration|safety"
)
# Otras ingenierías/especialidades: si el título las pide explícitamente no se
# consulta el detalle (no es un puesto para ingeniería en minas).
_OTHER_ENGINEERING_LOCAL_RE = re.compile(
    r"mecanic|electric|electronic|quimic|industrial|estructural|geotecnic|geotechnical|"
    r"geomecanic|ambiental|obras civiles|construccion|automatizacion|instrumentacion|"
    r"telecomunicaciones|mecatronica|electromecanica"
)


def _candidate_title_for_detail(title: str) -> bool:
    ft = fold(title)
    if not _ENTRY_LOCAL_RE.search(ft):
        return False
    if _MINING_CAREER_LOCAL_RE.search(ft):
        return True
    if _NON_ENGINEERING_LOCAL_RE.search(ft):
        return False
    if _OTHER_ENGINEERING_LOCAL_RE.search(ft):
        return False
    return True


_MINING_HINT_RE = re.compile(
    r"\b(?:miner\w*|minas?|codelco|collahuasi|escondida|pelambres|centinela|zaldivar|antucoya|"
    r"teck|kinross|anglo|lundin|sqm|albemarle|capstone|gold\s*fields|cmp|glencore|bhp|amsa|"
    r"pucobre|orica|enaex|ecometales|metso|sandvik|epiroc|weir|komatsu|finning|antofagasta\s+minerals|"
    r"faena|sernageomin|enami|wood|jri|ausenco|worley|hatch|bechtel|fluor|sgs|bureau\s+veritas|alkal)\b"
)


def _mining_hint(title: str, company: str = "") -> bool:
    return bool(_MINING_HINT_RE.search(fold(f"{title} {company}")))


def _detail_cap(config: Dict[str, Any], key: str, env_name: str, default: int = 8) -> int:
    raw = config.get(key)
    if raw in (None, ""):
        raw = os.getenv(env_name, str(default))
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        return default


def _parse_jobposting_ld(soup: BeautifulSoup) -> Optional[Dict[str, Any]]:
    for sc in soup.find_all("script", type="application/ld+json"):
        raw = sc.string or sc.get_text() or ""
        if not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except Exception:
            continue
        objs: List[Any] = []
        if isinstance(data, list):
            objs = data
        elif isinstance(data, dict):
            if "@graph" in data and isinstance(data["@graph"], list):
                objs = data["@graph"]
            else:
                objs = [data]
        for obj in objs:
            if not isinstance(obj, dict):
                continue
            typ = obj.get("@type")
            if typ == "JobPosting" or (isinstance(typ, list) and "JobPosting" in typ):
                return obj
    return None


def _location_from_jobposting(obj: Dict[str, Any]) -> str:
    loc = obj.get("jobLocation")
    if isinstance(loc, list):
        loc = loc[0] if loc else None
    if not isinstance(loc, dict):
        return clean_html(loc) if isinstance(loc, str) else ""
    addr = loc.get("address")
    if isinstance(addr, list):
        addr = addr[0] if addr else None
    if isinstance(addr, dict):
        parts = [
            clean_html(addr.get("addressLocality")),
            clean_html(addr.get("addressRegion")),
            clean_html(addr.get("addressCountry")),
        ]
        return ", ".join(x for x in parts if x)
    return clean_html(loc.get("name"))


def _fetch_jobposting_detail(sess: requests.Session, link: str) -> Optional[Dict[str, Any]]:
    """Lee el JSON-LD JobPosting de una oferta externa (Chiletrabajos, Finning, etc.).

    Se usa para avisos de TrabajaEnMineria cuyo jobs.json trae un extracto corto.
    Devuelve None si la página no responde o no trae JobPosting con descripción.
    """
    try:
        resp = _get(sess, link, timeout=20)
    except Exception:
        return None
    if resp.status_code >= 400:
        return None
    soup = BeautifulSoup(resp.text, "html.parser")
    obj = _parse_jobposting_ld(soup)
    if not obj:
        return None
    out: Dict[str, Any] = {}
    description = clean_html(obj.get("description"))
    if not description:
        return None
    out["description"] = description
    title = clean_html(obj.get("title"))
    if not title:
        h1 = soup.find("h1")
        if h1:
            title = clean_html(h1.get_text(" ", strip=True))
    if not title:
        og = soup.find("meta", property="og:title")
        if og and og.get("content"):
            title = re.sub(r"\s*[|\-–—]\s*Chiletrabajos\s*$", "", clean_html(og["content"]), flags=re.I)
    if title:
        out["title"] = title
    org = obj.get("hiringOrganization")
    if isinstance(org, dict):
        name = clean_html(org.get("name"))
        if name:
            out["company"] = name
    location = _location_from_jobposting(obj)
    if location:
        out["location"] = location
    return out


def _fetch_computrabajo_detail(sess: requests.Session, link: str) -> Optional[Dict[str, Any]]:
    try:
        resp = _get(sess, link, timeout=20)
    except Exception:
        return None
    if resp.status_code >= 400:
        return None
    soup = BeautifulSoup(resp.text, "html.parser")
    out: Dict[str, Any] = {}
    obj = _parse_jobposting_ld(soup)
    if obj:
        out["title"] = clean_html(obj.get("title"))
        out["description"] = clean_html(obj.get("description"))
        org = obj.get("hiringOrganization")
        if isinstance(org, dict):
            out["company"] = clean_html(org.get("name"))
        out["location"] = _location_from_jobposting(obj)
        date_posted = str(obj.get("datePosted") or "").strip()
        if date_posted:
            out["date_posted"] = date_posted[:10]
    if not out.get("description"):
        el = soup.select_one(
            "[data-testid='job-description'], .description_offer, .box_description, .offer-description, article"
        )
        if el:
            out["description"] = clean_html(el.get_text(" ", strip=True))
    return out


def fetch_computrabajo(
    sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]
) -> List[Dict[str, Any]]:
    # Sin slugs de práctica/memoria: el monitor solo busca trabajo de entrada
    # (aprendiz/trainee/junior/sin experiencia) desde el 2026-12-31.
    slugs = [
        "trabajo-de-mineria",
        "trabajo-de-ingeniero-civil-en-minas",
        "trabajo-de-trainee",
        "trabajo-de-aprendiz",
        "trabajo-de-junior",
        "trabajo-de-sin-experiencia",
    ]
    base = "https://cl.computrabajo.com/"
    cards: Dict[str, Dict[str, Any]] = {}
    ok_pages = 0
    last_error = ""

    for slug in slugs:
        url = base + slug
        try:
            resp = _get(sess, url, timeout=20)
        except SourceError as exc:
            last_error = str(exc)
            continue
        if resp.status_code >= 400:
            last_error = f"HTTP {resp.status_code} en {url}"
            continue
        ok_pages += 1
        soup = BeautifulSoup(resp.text, "html.parser")
        for art in soup.select("article.box_offer"):
            h = art.find(["h2", "h1"])
            a = h.find("a", href=True) if h else None
            if not a:
                continue
            title = clean_html(a.get_text(" ", strip=True).replace("Postulado", "").replace("Vista", ""))
            href = a.get("href", "")
            if not href:
                continue
            link = href.split("#", 1)[0]
            if link.startswith("/"):
                link = "https://cl.computrabajo.com" + link
            cid = str(art.get("data-id") or art.get("id") or "").strip()
            if not cid:
                m_id = re.search(r"-([A-F0-9]{16,})$", link, re.I)
                cid = m_id.group(1) if m_id else hashlib.sha1(link.encode()).hexdigest()[:16]
            if cid in cards or cid in known_ids:
                continue
            ps = art.find_all("p", recursive=False)
            company = ""
            location = ""
            published_text = ""
            if ps:
                # En las tarjetas de Computrabajo: empresa, ubicación, antigüedad.
                p_company = ps[0]
                p_loc = ps[1] if len(ps) > 1 else None
                p_aux = ps[2] if len(ps) > 2 else None
                a_comp = p_company.find("a")
                company = clean_html((a_comp or p_company).get_text(" ", strip=True))
                # Quitar calificación si viene pegada (poco frecuente).
                company = re.sub(r"^\d+([.,]\d+)?\s*", "", company).strip()
                if p_loc is not None:
                    location = clean_html(p_loc.get_text(" ", strip=True))
                if p_aux is not None:
                    published_text = clean_html(p_aux.get_text(" ", strip=True))
            cards[cid] = {
                "id": cid,
                "title": title,
                "company": company,
                "location": location,
                "link": link,
                "published_text": published_text,
                "slug": slug,
            }

    if ok_pages == 0 and not cards:
        raise SourceError(last_error or "no se pudo consultar Computrabajo")

    items: List[Dict[str, Any]] = []
    details_done = 0
    enrich = bool(config.get("enrich", True))
    max_details = _detail_cap(config, "computrabajo_max_details", "COMPUTRABAJO_MAX_DETAILS", 8)
    detail_for: Dict[str, Dict[str, Any]] = {}
    if enrich and max_details > 0:
        # Primero los avisos con pinta minera; el resto solo si sobra cupo.
        candidates = [
            (cid, c) for cid, c in cards.items() if _candidate_title_for_detail(c["title"])
        ]
        candidates.sort(key=lambda cc: 0 if _mining_hint(cc[1]["title"], cc[1]["company"]) else 1)
        for cid, c in candidates:
            if details_done >= max_details:
                break
            details_done += 1
            detail = _fetch_computrabajo_detail(sess, c["link"])
            if detail:
                detail_for[cid] = detail
    for cid, c in cards.items():
        title = c["title"]
        description = ""
        detail: Optional[Dict[str, Any]] = detail_for.get(cid)
        if detail:
            title = detail.get("title") or title
            company = detail.get("company") or c["company"]
            location = detail.get("location") or c["location"]
            description = detail.get("description") or ""
            date_posted = detail.get("date_posted")
            if date_posted:
                date_local, date_gmt = _date_only_fields(date_posted)
            else:
                rel = _parse_relative_date(c["published_text"])
                if rel is not None:
                    local = rel.astimezone(_chile_tz())
                    date_local, date_gmt = _fields_from_local(local.replace(tzinfo=None))
                else:
                    date_local, date_gmt = _now_fields()
        else:
            company = c["company"]
            location = c["location"]
            rel = _parse_relative_date(c["published_text"])
            if rel is not None:
                local = rel.astimezone(_chile_tz())
                date_local, date_gmt = _fields_from_local(local.replace(tzinfo=None))
            else:
                date_local, date_gmt = _now_fields()

        items.append(
            make_item(
                source_id="computrabajo",
                source_name="Computrabajo",
                item_id=cid,
                title=title,
                link=c["link"],
                date_local=date_local,
                date_gmt=date_gmt,
                company=company,
                location=location,
                excerpt=description[:500] if description else "",
                content=description,
                is_listing=True,
                published_text=c["published_text"],
            )
        )
    return items


# --------------------------------------------------------------------------
# 7) Laborum Chile (API interna pública con header x-site-id)
# --------------------------------------------------------------------------

def fetch_laborum(
    sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]
) -> List[Dict[str, Any]]:
    api_url = "https://www.laborum.cl/api/avisos/searchV2"
    area = "mineria-petroleo-y-gas"
    # Solo trabajo de entrada; las búsquedas de práctica/memoria se quitaron
    # porque el usuario ya encontró práctica (2026-12-31).
    requests_spec: List[Tuple[str, List[Dict[str, str]], int]] = [
        ("trainee", [{"id": "area", "value": area}], 30),
        ("aprendiz", [{"id": "area", "value": area}], 30),
        ("junior", [{"id": "area", "value": area}], 30),
        ("sin experiencia", [{"id": "area", "value": area}], 30),
        ("trainee", [], 30),
        ("aprendiz", [], 20),
        ("junior", [], 30),
        ("graduados", [], 20),
        ("primer empleo", [], 20),
    ]
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "Origin": "https://www.laborum.cl",
        "Referer": "https://www.laborum.cl/",
        "x-site-id": "BMCL",
        "x-pre-session-token": str(uuid.uuid4()),
    }

    raw_by_id: Dict[str, Dict[str, Any]] = {}
    ok_calls = 0
    last_error = ""
    for query, filtros, page_size in requests_spec:
        payload = {"filtros": filtros, "query": query, "internacional": False}
        params = {"pageSize": page_size, "page": 0, "sort": "RECIENTES"}
        try:
            resp = sess.post(api_url, params=params, json=payload, headers=headers, timeout=25)
        except requests.RequestException as exc:
            last_error = str(exc)
            continue
        if resp.status_code >= 400:
            last_error = f"HTTP {resp.status_code} en Laborum"
            continue
        try:
            data = resp.json()
        except ValueError:
            last_error = "respuesta no JSON de Laborum"
            continue
        ok_calls += 1
        content = data.get("content") if isinstance(data, dict) else None
        if not isinstance(content, list):
            continue
        for raw in content:
            if not isinstance(raw, dict):
                continue
            rid = str(raw.get("id") or "").strip()
            if not rid or rid in known_ids or rid in raw_by_id:
                continue
            raw_by_id[rid] = raw

    if ok_calls == 0:
        raise SourceError(last_error or "no se pudo consultar Laborum")

    items: List[Dict[str, Any]] = []
    for rid, raw in raw_by_id.items():
        empresa = raw.get("empresa")
        if isinstance(empresa, dict):
            company = empresa.get("nombre") or empresa.get("name") or ""
        else:
            company = str(empresa or "")
        loc = raw.get("localizacion")
        if isinstance(loc, dict):
            location = (
                loc.get("nombre")
                or loc.get("name")
                or ", ".join(str(loc.get(k) or "") for k in ("comuna", "region", "pais") if loc.get(k))
            )
        else:
            location = str(loc or "")
        if _is_foreign_location(location):
            continue

        dt = _parse_datetime_flexible(raw.get("fechaHoraPublicacion") or raw.get("fechaPublicacion"))
        if dt is not None:
            date_local, date_gmt = _fields_from_local(dt)
        else:
            date_local, date_gmt = _now_fields()

        detalle = clean_html(raw.get("detalle"))
        items.append(
            make_item(
                source_id="laborum",
                source_name="Laborum",
                item_id=rid,
                title=raw.get("titulo"),
                link=f"https://www.laborum.cl/empleos/{rid}.html",
                date_local=date_local,
                date_gmt=date_gmt,
                company=company,
                location=location,
                excerpt=detalle[:500],
                content=detalle,
                is_listing=True,
            )
        )
    return items


# --------------------------------------------------------------------------
# 8) Trabajando.com (Nuxt SSR: __NUXT_DATA__)
# --------------------------------------------------------------------------

def _resolve_nuxt(raw: List[Any], index: Any, memo: Optional[Dict[int, Any]] = None, depth: int = 0) -> Any:
    if not isinstance(index, int) or isinstance(index, bool) or index < 0 or index >= len(raw):
        return index
    if depth > 50:
        return None
    if memo is None:
        memo = {}
    if index in memo:
        return memo[index]
    val = raw[index]
    if isinstance(val, list):
        memo[index] = []
        out = [_resolve_nuxt(raw, x, memo, depth + 1) for x in val]
        # Sustituir el placeholder (también cubre referencias cíclicas sin explotar).
        memo[index] = out
        return out
    if isinstance(val, dict):
        memo[index] = {}
        out_dict: Dict[str, Any] = {}
        memo[index] = out_dict
        for k, x in val.items():
            out_dict[k] = _resolve_nuxt(raw, x, memo, depth + 1)
        return out_dict
    memo[index] = val
    return val


def _fetch_trabajando_page(
    sess: requests.Session, landing: str, known_ids: Set[str]
) -> Tuple[List[Dict[str, Any]], bool]:
    url = f"https://www.trabajando.cl/trabajo-{landing}"
    resp = _get(sess, url, timeout=30)
    if resp.status_code >= 400:
        raise SourceError(f"HTTP {resp.status_code} en {url}")
    soup = BeautifulSoup(resp.text, "html.parser")
    sc = soup.find("script", id="__NUXT_DATA__")
    if not sc or not (sc.string or sc.get_text()):
        raise SourceError(f"sin __NUXT_DATA__ en {url}")
    try:
        raw = json.loads(sc.string or sc.get_text())
    except ValueError as exc:
        raise SourceError(f"__NUXT_DATA__ inválido en {url}") from exc
    if not isinstance(raw, list):
        raise SourceError(f"formato inesperado en {url}")

    items: List[Dict[str, Any]] = []
    seen_in_page: Set[str] = set()
    for i, val in enumerate(raw):
        if not (isinstance(val, dict) and "idOferta" in val and "nombreCargo" in val and "fechaPublicacion" in val):
            continue
        job = _resolve_nuxt(raw, i, {}, 0)
        if not isinstance(job, dict):
            continue
        jid = str(job.get("idOferta") or "").strip()
        if not jid or jid in known_ids or jid in seen_in_page:
            continue
        seen_in_page.add(jid)
        title = clean_html(job.get("nombreCargo"))
        if not title:
            continue
        company = clean_html(job.get("nombreEmpresa"))
        location = clean_html(job.get("ubicacion"))
        descripcion = clean_html(job.get("descripcionOferta"))
        jornada = clean_html(job.get("nombreJornada"))
        extra = f"Jornada: {jornada}" if jornada else ""
        if _is_foreign_location(location):
            continue

        dt = _parse_datetime_flexible(job.get("fechaPublicacion"))
        if dt is not None:
            date_local, date_gmt = _fields_from_local(dt)
        else:
            date_local, date_gmt = _now_fields()

        slug = f"{jid}-{slugify(title)}" if slugify(title) else jid
        link = f"https://www.trabajando.cl/trabajo-{landing}/trabajo/{slug}"
        item = make_item(
            source_id="trabajando",
            source_name="Trabajando.com",
            item_id=jid,
            title=title,
            link=link,
            date_local=date_local,
            date_gmt=date_gmt,
            company=company,
            location=location,
            excerpt=descripcion[:500],
            content=descripcion,
            extra_text=extra,
            is_listing=True,
        )
        item["_landing"] = landing
        items.append(item)
    return items, True


def _fetch_trabajando_detail(sess: requests.Session, oid: str) -> Optional[Dict[str, Any]]:
    """Detalle JSON de una oferta (descripción completa, requisitos, carreras, slug)."""
    url = f"https://www.trabajando.cl/api/ofertas/{oid}"
    try:
        resp = _get(sess, url, timeout=20, headers={"Accept": "application/json"})
    except Exception:
        return None
    if resp.status_code >= 400:
        return None
    try:
        data = resp.json()
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _trabajando_location(data: Dict[str, Any]) -> str:
    loc = data.get("ubicacion")
    if isinstance(loc, dict):
        parts = [loc.get("nombreComuna"), loc.get("nombreRegion"), loc.get("nombrePais")]
        return ", ".join(clean_html(x) for x in parts if clean_html(x))
    return clean_html(loc)


def fetch_trabajando(
    sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]
) -> List[Dict[str, Any]]:
    # Sin landing de práctica profesional (búsqueda desactivada).
    landings = ["mineria", "sin-experiencia"]
    items_by_id: Dict[str, Dict[str, Any]] = {}
    ok = 0
    errors: List[str] = []
    for landing in landings:
        try:
            page_items, _ = _fetch_trabajando_page(sess, landing, known_ids)
        except Exception as exc:
            errors.append(str(exc))
            continue
        ok += 1
        for it in page_items:
            items_by_id.setdefault(it["id"], it)
    if ok == 0:
        raise SourceError("; ".join(errors) or "no se pudo consultar Trabajando.com")

    enrich = bool(config.get("enrich", True))
    max_details = _detail_cap(config, "trabajando_max_details", "TRABAJANDO_MAX_DETAILS", 8)
    if enrich and max_details > 0:
        candidates = [
            it for it in items_by_id.values() if _candidate_title_for_detail(it["title"])
        ]
        candidates.sort(key=lambda it: 0 if _mining_hint(it["title"], it.get("company", "")) else 1)
        for it in candidates[:max_details]:
            data = _fetch_trabajando_detail(sess, it["id"])
            if not data:
                continue
            jid = it["id"]
            title = clean_html(data.get("nombreCargo")) or it["title"]
            company = clean_html(data.get("nombreEmpresaFantasia")) or it.get("company", "")
            location = _trabajando_location(data) or it.get("location", "")
            descripcion = clean_html(data.get("descripcionOferta"))
            requisitos = clean_html(data.get("requisitosMinimos"))
            carreras = data.get("carreras")
            carreras_txt = ""
            if isinstance(carreras, list):
                names = []
                for c in carreras:
                    if isinstance(c, dict):
                        n = clean_html(c.get("nombreCarrera") or c.get("nombre") or "")
                    else:
                        n = clean_html(c)
                    if n:
                        names.append(n)
                carreras_txt = ", ".join(dict.fromkeys(names))
            extras = []
            tipo_cargo = clean_html(data.get("nombreTipoCargo"))
            jornada = clean_html(data.get("nombreJornada"))
            experiencia = clean_html(data.get("nombreOperadorExperiencia"))
            if tipo_cargo:
                extras.append(f"Tipo de cargo: {tipo_cargo}")
            if jornada:
                extras.append(f"Jornada: {jornada}")
            if experiencia:
                extras.append(f"Experiencia: {experiencia}")
            if carreras_txt:
                extras.append(f"Carreras: {carreras_txt}")
            full = " ".join(x for x in (descripcion, requisitos) if x)
            landing = it.get("_landing") or "mineria"
            slug = str(data.get("slug") or "").strip()
            link = (
                f"https://www.trabajando.cl/trabajo-{landing}/trabajo/{slug}"
                if slug
                else it.get("link", "")
            )
            # La tarjeta suele traer hora exacta; el detalle solo fecha (dd/mm/yyyy).
            # Mantener la hora de la tarjeta si es el mismo día.
            date_local, date_gmt = it.get("date_local", ""), it.get("date_gmt", "")
            dt = _parse_datetime_flexible(data.get("fechaPublicacion"))
            if dt is not None:
                d_local, d_gmt = _fields_from_local(dt)
                if not date_local or str(date_local)[:10] != d_local[:10]:
                    date_local, date_gmt = d_local, d_gmt
            rebuilt = make_item(
                source_id="trabajando",
                source_name="Trabajando.com",
                item_id=jid,
                title=title,
                link=link,
                date_local=date_local,
                date_gmt=date_gmt,
                company=company,
                location=location,
                excerpt=full[:500],
                content=full,
                extra_text=" ".join(extras),
                is_listing=True,
            )
            rebuilt["_landing"] = landing
            items_by_id[jid] = rebuilt

    result: List[Dict[str, Any]] = []
    for it in items_by_id.values():
        it.pop("_landing", None)
        result.append(it)
    return result


# --------------------------------------------------------------------------
# 9) LinkedIn (búsqueda pública de invitados; detalle solo para candidatos)
# --------------------------------------------------------------------------

def _fetch_linkedin_detail(
    sess: requests.Session, link: str
) -> Tuple[Optional[Dict[str, Any]], int]:
    """Devuelve (detalle, status HTTP). status 0 indica error de red."""
    try:
        resp = _get(sess, link, timeout=20, headers={"Accept": "text/html,application/xhtml+xml"})
    except Exception:
        return None, 0
    if resp.status_code >= 400:
        return None, resp.status_code
    soup = BeautifulSoup(resp.text, "html.parser")
    out: Dict[str, Any] = {}
    obj = _parse_jobposting_ld(soup)
    if obj:
        out["description"] = clean_html(obj.get("description"))
        org = obj.get("hiringOrganization")
        if isinstance(org, dict):
            out["company"] = clean_html(org.get("name"))
        out["location"] = _location_from_jobposting(obj)
        title = obj.get("title")
        if title:
            out["title"] = clean_html(title)
        date_posted = str(obj.get("datePosted") or "").strip()
        if date_posted:
            out["date_posted"] = date_posted[:10]
    if not out.get("description"):
        el = soup.select_one(
            ".show-more-less-html__markup, .description__text, .jobs-description__content, "
            ".jobs-box__html-content, .decorated-job-posting__details"
        )
        if el:
            out["description"] = clean_html(el.get_text(" ", strip=True))
    return (out or None), resp.status_code


def fetch_linkedin(
    sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]
) -> List[Dict[str, Any]]:
    # Solo trabajo de entrada (sin prácticas/memorias).
    queries = [
        "trainee mineria",
        "trainee ingenieria minas",
        "aprendiz mineria",
        "junior mineria",
        "sin experiencia mineria",
        "graduados mineria programa",
        "ingeniero civil en minas junior",
        "ingeniero de minas junior",
        "primer empleo ingeniero minas",
    ]
    base = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
    cards: Dict[str, Dict[str, Any]] = {}
    ok = 0
    last_error = ""
    for q in queries:
        params = {"keywords": q, "location": "Chile", "start": 0}
        try:
            resp = sess.get(
                base,
                params=params,
                timeout=25,
                headers={"Accept": "text/html,application/xhtml+xml", "Referer": "https://www.linkedin.com/jobs/"},
            )
        except requests.RequestException as exc:
            last_error = str(exc)
            continue
        if resp.status_code >= 400:
            last_error = f"HTTP {resp.status_code} en LinkedIn"
            continue
        ok += 1
        soup = BeautifulSoup(resp.text, "html.parser")
        for li in soup.select("li"):
            a = li.select_one("a.base-card__full-link") or li.select_one("a[href*='/jobs/view/']")
            if not a or not a.get("href"):
                continue
            link = a["href"].split("?", 1)[0].strip()
            urn = li.get("data-entity-urn") or ""
            m_urn = re.search(r"(\d+)$", urn)
            m_url = re.search(r"-(\d+)$", link)
            jid = (m_urn.group(1) if m_urn else (m_url.group(1) if m_url else ""))
            if not jid:
                jid = hashlib.sha1(link.encode()).hexdigest()[:16]
            if jid in cards or jid in known_ids:
                continue
            title_el = li.select_one(".base-search-card__title")
            comp_el = li.select_one(".base-search-card__subtitle")
            loc_el = li.select_one(".job-search-card__location")
            time_el = li.select_one("time")
            title = clean_html(title_el.get_text(" ", strip=True) if title_el else "")
            if not title:
                continue
            company = clean_html(comp_el.get_text(" ", strip=True) if comp_el else "")
            location = clean_html(loc_el.get_text(" ", strip=True) if loc_el else "")
            date_val = str(time_el.get("datetime") or "").strip() if time_el else ""
            date_local, date_gmt = _date_only_fields(date_val) if date_val else _now_fields()
            if _is_foreign_location(location):
                continue
            cards[jid] = {
                "id": jid,
                "title": title,
                "company": company,
                "location": location,
                "link": link,
                "date_local": date_local,
                "date_gmt": date_gmt,
            }

    if ok == 0 and not cards:
        raise SourceError(last_error or "no se pudo consultar LinkedIn")

    items: List[Dict[str, Any]] = []
    enrich = bool(config.get("enrich", True))
    max_details = _detail_cap(config, "linkedin_max_details", "LINKEDIN_MAX_DETAILS", 8)
    detail_for: Dict[str, Dict[str, Any]] = {}
    if enrich and max_details > 0:
        candidates = [
            (jid, c) for jid, c in cards.items() if _candidate_title_for_detail(c["title"])
        ]
        candidates.sort(key=lambda jc: 0 if _mining_hint(jc[1]["title"], jc[1]["company"]) else 1)
        details_done = 0
        for jid, c in candidates:
            if details_done >= max_details:
                break
            if details_done > 0:
                time.sleep(1.5)  # evitar el límite de peticiones (429) de invitados
            details_done += 1
            detail, status = _fetch_linkedin_detail(sess, c["link"])
            if detail:
                detail_for[jid] = detail
            if status == 429:
                log("LinkedIn: límite de peticiones (429); se omiten más detalles en esta corrida")
                break
    for jid, c in cards.items():
        title = c["title"]
        company = c["company"]
        location = c["location"]
        description = ""
        date_local, date_gmt = c["date_local"], c["date_gmt"]
        detail = detail_for.get(jid)
        if detail:
            title = detail.get("title") or title
            company = detail.get("company") or company
            location = detail.get("location") or location
            description = detail.get("description") or ""
            if detail.get("date_posted"):
                date_local, date_gmt = _date_only_fields(detail["date_posted"])
        items.append(
            make_item(
                source_id="linkedin",
                source_name="LinkedIn",
                item_id=jid,
                title=title,
                link=c["link"],
                date_local=date_local,
                date_gmt=date_gmt,
                company=company,
                location=location,
                excerpt=description[:500] if description else "",
                content=description,
                is_listing=True,
            )
        )
    return items


# --------------------------------------------------------------------------
# 10) Chiletrabajos (búsqueda HTML directa; detalle JSON-LD para candidatos)
# --------------------------------------------------------------------------

# Palabras de entrada en búsqueda simple (el buscador trata las frases largas
# como coincidencia exacta y suelen dar 0 resultados; por eso una palabra).
_CHILETRABAJOS_QUERIES = ["trainee", "aprendiz", "graduado", "junior"]
_CHILETRABAJOS_PAGE_SIZE = 30


def _chiletrabajos_card(card: Any) -> Optional[Dict[str, Any]]:
    a = card.select_one("h2.title a[href]") or card.find("a", href=re.compile(r"/trabajo/"))
    if not a or not a.get("href"):
        return None
    link = a["href"].strip()
    if link.startswith("/"):
        link = "https://www.chiletrabajos.cl" + link
    m_id = re.search(r"-(\d{5,})(?:$|[/?#])", link)
    jid = m_id.group(1) if m_id else hashlib.sha1(link.encode("utf-8", errors="replace")).hexdigest()[:16]
    title = clean_html(a.get_text(" ", strip=True))
    if not title:
        return None

    company = ""
    location = ""
    metas = card.select("h3.meta")
    if metas:
        meta0 = metas[0]
        loc_a = meta0.select_one("a[href*='/ciudad/']")
        if loc_a:
            location = clean_html(loc_a.get_text(" ", strip=True))
        company = clean_html(meta0.get_text(" ", strip=True))
        if location:
            company = company.replace(location, " ")
        company = re.sub(r"[,\-–]\s*$", "", company).strip(" ,-–")

    date_local, date_gmt = _now_fields()
    for meta in metas[1:]:
        dt = _parse_datetime_flexible(meta.get_text(" ", strip=True))
        if dt is not None:
            date_local, date_gmt = _fields_from_local(dt)
            break

    desc_el = card.select_one("p.description")
    excerpt = clean_html(desc_el.get_text(" ", strip=True)) if desc_el else ""
    return {
        "id": jid,
        "title": title,
        "company": company,
        "location": location,
        "link": link.split("#", 1)[0],
        "date_local": date_local,
        "date_gmt": date_gmt,
        "excerpt": excerpt,
    }


def fetch_chiletrabajos(
    sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]
) -> List[Dict[str, Any]]:
    max_pages = max(1, int(config.get("chiletrabajos_pages") or os.getenv("CHILETRABAJOS_PAGES", "2")))
    cards: Dict[str, Dict[str, Any]] = {}
    ok_calls = 0
    last_error = ""

    for query in _CHILETRABAJOS_QUERIES:
        for page in range(max_pages):
            offset = page * _CHILETRABAJOS_PAGE_SIZE
            url = "https://www.chiletrabajos.cl/encuentra-un-empleo"
            if offset:
                url = f"{url}/{offset}"
            try:
                resp = _get(
                    sess,
                    url,
                    params={"2": query, "f": "2"},  # f=2 ordena por fecha
                    timeout=25,
                )
            except SourceError as exc:
                last_error = str(exc)
                break
            if resp.status_code >= 400:
                last_error = f"HTTP {resp.status_code} en Chiletrabajos q={query}"
                break
            ok_calls += 1
            soup = BeautifulSoup(resp.text, "html.parser")
            page_cards = [c for c in (_chiletrabajos_card(el) for el in soup.select("div.job-item")) if c]
            if not page_cards:
                break
            new_in_page = 0
            for c in page_cards:
                if c["id"] in cards or c["id"] in known_ids:
                    continue
                cards[c["id"]] = c
                new_in_page += 1
            # Página completamente conocida: no hace falta seguir paginando.
            if new_in_page == 0:
                break

    if ok_calls == 0:
        raise SourceError(last_error or "no se pudo consultar Chiletrabajos")

    items: List[Dict[str, Any]] = []
    for c in cards.values():
        if _is_foreign_location(c["location"]):
            continue
        items.append(
            make_item(
                source_id="chiletrabajos",
                source_name="Chiletrabajos",
                item_id=c["id"],
                title=c["title"],
                link=c["link"],
                date_local=c["date_local"],
                date_gmt=c["date_gmt"],
                company=c["company"],
                location=c["location"],
                excerpt=c["excerpt"][:500],
                content=c["excerpt"],
                is_listing=True,
            )
        )

    # Detalle JSON-LD para candidatos (las tarjetas traen extracto recortado).
    enrich = bool(config.get("enrich", True))
    max_details = _detail_cap(
        config, "chiletrabajos_max_details", "CHILETRABAJOS_MAX_DETAILS", 8
    )
    if enrich and max_details > 0 and items:
        candidates = [it for it in items if _candidate_title_for_detail(it["title"])]
        candidates.sort(
            key=lambda it: 0 if _mining_hint(it["title"], it.get("company", "")) else 1
        )
        for it in candidates[:max_details]:
            detail = _fetch_jobposting_detail(sess, it["link"])
            if not detail or not detail.get("description"):
                continue
            desc = detail["description"]
            # La tarjeta a veces trae el título cortado con "…"; el JSON-LD lo
            # trae completo.
            if detail.get("title") and len(detail["title"]) > len(it["title"]):
                it["title"] = detail["title"]
            it["content"] = desc
            it["excerpt"] = desc[:500]
            if detail.get("company") and not it.get("company"):
                it["company"] = detail["company"]
            if detail.get("location") and not it.get("location"):
                it["location"] = detail["location"]
            it["text"] = re.sub(
                r"\s+",
                " ",
                " ".join(
                    p
                    for p in (it["title"], it.get("company", ""), it.get("location", ""), desc)
                    if p
                ),
            ).strip()
    return items


# --------------------------------------------------------------------------
# 11) FirstJob (portal de primer empleo/trainee/junior; HTML SSR)
# --------------------------------------------------------------------------

_FIRSTJOB_QUERIES = ["trainee", "aprendiz", "junior", "graduado", "primer empleo"]


def fetch_firstjob(
    sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]
) -> List[Dict[str, Any]]:
    max_pages = max(1, int(config.get("firstjob_pages") or os.getenv("FIRSTJOB_PAGES", "2")))
    cards: Dict[str, Dict[str, Any]] = {}
    ok_calls = 0
    last_error = ""

    for query in _FIRSTJOB_QUERIES:
        for page in range(1, max_pages + 1):
            try:
                resp = _get(
                    sess,
                    "https://firstjob.me/ofertas",
                    params={"title": query, "page": page},
                    timeout=25,
                )
            except SourceError as exc:
                last_error = str(exc)
                break
            if resp.status_code >= 400:
                last_error = f"HTTP {resp.status_code} en FirstJob q={query}"
                break
            ok_calls += 1
            soup = BeautifulSoup(resp.text, "html.parser")
            page_cards = soup.select("div.card-job")
            if not page_cards:
                break
            new_in_page = 0
            for card in page_cards:
                a = card.select_one("a[href^='/oferta/']")
                if not a:
                    continue
                href = a["href"].split("?", 1)[0]
                m = re.match(r"/oferta/(\d+)(?:/|$)", href)
                if not m:
                    continue
                jid = m.group(1)
                if jid in cards or jid in known_ids:
                    continue
                title_el = card.select_one(".card-job-top--info-heading")
                title = clean_html(title_el.get_text(" ", strip=True) if title_el else "")
                if not title:
                    title = slugify(href.rstrip("/").split("/")[-1]).replace("-", " ")
                comp_el = card.select_one(".card-job-top--company")
                loc_el = card.select_one(".card-job-top--location")
                desc_el = card.select_one(".card-job-description")
                cards[jid] = {
                    "id": jid,
                    "title": title,
                    "company": clean_html(comp_el.get_text(" ", strip=True) if comp_el else ""),
                    "location": clean_html(loc_el.get_text(" ", strip=True) if loc_el else ""),
                    "excerpt": clean_html(desc_el.get_text(" ", strip=True) if desc_el else ""),
                    "link": "https://firstjob.me" + href,
                }
                new_in_page += 1
            if new_in_page == 0:
                break

    if ok_calls == 0:
        raise SourceError(last_error or "no se pudo consultar FirstJob")

    items: List[Dict[str, Any]] = []
    for c in cards.values():
        if _is_foreign_location(c["location"]):
            continue
        date_local, date_gmt = _now_fields()
        items.append(
            make_item(
                source_id="firstjob",
                source_name="FirstJob",
                item_id=c["id"],
                title=c["title"],
                link=c["link"],
                date_local=date_local,
                date_gmt=date_gmt,
                company=c["company"],
                location=c["location"],
                excerpt=c["excerpt"][:500],
                content=c["excerpt"],
                is_listing=True,
            )
        )

    # La descripción completa vive en la ficha; se consulta solo a candidatos.
    enrich = bool(config.get("enrich", True))
    max_details = _detail_cap(config, "firstjob_max_details", "FIRSTJOB_MAX_DETAILS", 12)
    if enrich and max_details > 0 and items:
        candidates = [it for it in items if _candidate_title_for_detail(it["title"])]
        candidates.sort(
            key=lambda it: 0 if _mining_hint(it["title"], it.get("company", "")) else 1
        )
        for it in candidates[:max_details]:
            try:
                resp = _get(sess, it["link"], timeout=20)
            except SourceError:
                continue
            if resp.status_code >= 400:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            main = soup.select_one("main") or soup
            desc = clean_html(main.get_text(" ", strip=True))
            if len(desc) <= len(it["title"]) + 80:
                continue
            it["content"] = desc
            it["excerpt"] = desc[:500]
            it["text"] = re.sub(
                r"\s+",
                " ",
                " ".join(
                    p
                    for p in (it["title"], it.get("company", ""), it.get("location", ""), desc)
                    if p
                ),
            ).strip()
    return items


# --------------------------------------------------------------------------
# 12) Bolsa Nacional de Empleo (BNE, API pública del Estado)
# --------------------------------------------------------------------------

_BNE_QUERIES = ["trainee", "aprendiz", "junior", "graduado", "mineria", "minas"]
_BNE_PAGE_SIZE = 25


def fetch_bne(
    sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]
) -> List[Dict[str, Any]]:
    max_pages = max(1, int(config.get("bne_pages") or os.getenv("BNE_PAGES", "2")))
    api = "https://www.bne.cl/api/ofertas/busqueda"
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Referer": "https://www.bne.cl/buscar-empleo",
        "Origin": "https://www.bne.cl",
    }
    offers: Dict[str, Dict[str, Any]] = {}
    ok_calls = 0
    last_error = ""

    for query in _BNE_QUERIES:
        for page in range(max_pages):
            try:
                resp = sess.post(
                    api,
                    params={"page": page, "size": _BNE_PAGE_SIZE},
                    headers=headers,
                    json={"texto": query},
                    timeout=25,
                )
            except requests.RequestException as exc:
                last_error = f"red BNE: {exc}"
                break
            if resp.status_code >= 400:
                last_error = f"HTTP {resp.status_code} en BNE q={query}"
                break
            try:
                data = resp.json()
            except ValueError:
                last_error = "respuesta no JSON de BNE"
                break
            ok_calls += 1
            content = data.get("content") if isinstance(data, dict) else None
            if not isinstance(content, list) or not content:
                break
            new_in_page = 0
            for o in content:
                if not isinstance(o, dict) or o.get("id") is None:
                    continue
                jid = str(o["id"])
                if jid in offers or jid in known_ids:
                    continue
                offers[jid] = o
                new_in_page += 1
            if new_in_page == 0:
                break

    if ok_calls == 0:
        raise SourceError(last_error or "no se pudo consultar BNE")

    items: List[Dict[str, Any]] = []
    for jid, o in offers.items():
        emp = o.get("empresario") if isinstance(o.get("empresario"), dict) else {}
        company = clean_html(emp.get("nombreComercial") or "")
        region = o.get("region") if isinstance(o.get("region"), dict) else {}
        comuna = o.get("comuna") if isinstance(o.get("comuna"), dict) else {}
        location = ", ".join(
            x for x in (clean_html(comuna.get("nombre")), clean_html(region.get("nombre"))) if x
        )
        if _is_foreign_location(location):
            continue
        date_local, date_gmt = _date_only_fields(str(o.get("fechaPublicacion") or ""))
        descripcion = clean_html(o.get("descripcion") or "")
        title = clean_html(o.get("nombrePuesto") or "")
        if not title:
            continue
        items.append(
            make_item(
                source_id="bne",
                source_name="Bolsa Nacional de Empleo",
                item_id=jid,
                title=title,
                link=f"https://www.bne.cl/ofertas/{jid}",
                date_local=date_local,
                date_gmt=date_gmt,
                company=company,
                location=location,
                excerpt=descripcion[:500],
                content=descripcion,
                is_listing=True,
            )
        )
    return items


# --------------------------------------------------------------------------
# Registro de fuentes (el orden importa solo para desempates de deduplicación)
# --------------------------------------------------------------------------

SOURCES: List[Dict[str, Any]] = [
    {
        "id": "chilepaisminero",
        "name": "Chile País Minero",
        "fetch": fetch_chilepaisminero,
        "retry_403": True,
    },
    {
        "id": "portalminero",
        "name": "Portal Minero",
        "fetch": fetch_portalminero,
        "retry_403": False,
    },
    {
        "id": "trabajaenmineria",
        "name": "TrabajaEnMineria",
        "fetch": fetch_trabajaenmineria,
        "retry_403": False,
    },
    {
        "id": "chiletrabajos",
        "name": "Chiletrabajos",
        "fetch": fetch_chiletrabajos,
        "retry_403": False,
    },
    {
        "id": "computrabajo",
        "name": "Computrabajo",
        "fetch": fetch_computrabajo,
        "retry_403": False,
    },
    {
        "id": "laborum",
        "name": "Laborum",
        "fetch": fetch_laborum,
        "retry_403": False,
    },
    {
        "id": "trabajando",
        "name": "Trabajando.com",
        "fetch": fetch_trabajando,
        "retry_403": False,
    },
    {
        "id": "linkedin",
        "name": "LinkedIn",
        "fetch": fetch_linkedin,
        "retry_403": False,
    },
    {
        "id": "firstjob",
        "name": "FirstJob",
        "fetch": fetch_firstjob,
        "retry_403": False,
    },
    {
        "id": "bne",
        "name": "Bolsa Nacional de Empleo",
        "fetch": fetch_bne,
        "retry_403": False,
    },
    {
        "id": "contutalento",
        "name": "ConTuTalento",
        "fetch": fetch_contutalento,
        "retry_403": False,
    },
    {
        "id": "conectaceim",
        "name": "Conecta CEIM",
        "fetch": fetch_conectaceim,
        "retry_403": False,
    },
]

SOURCES_BY_ID: Dict[str, Dict[str, Any]] = {s["id"]: s for s in SOURCES}
SOURCE_NAMES: Dict[str, str] = {s["id"]: s["name"] for s in SOURCES}
