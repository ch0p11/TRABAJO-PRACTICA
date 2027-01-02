"""Utilidades base compartidas por todas las fuentes."""

from __future__ import annotations

import html
import json
import os
import re
import unicodedata
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import Any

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


def _fields_from_local(dt: datetime) -> tuple[str, str]:
    """Convierte una fecha/hora local chilena (naive) a (local, UTC)."""
    if dt.tzinfo is None:
        aware = dt.replace(tzinfo=_chile_tz())
    else:
        aware = dt
    return aware.strftime("%Y-%m-%d %H:%M"), _iso_utc(aware)


def _fields_from_iso(value: str) -> tuple[str, str]:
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


def _now_fields() -> tuple[str, str]:
    now = _now_utc()
    local = now.astimezone(_chile_tz())
    return local.strftime("%Y-%m-%d %H:%M"), now.strftime("%Y-%m-%dT%H:%M:%S")


def _parse_datetime_flexible(value: Any) -> datetime | None:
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


def _date_only_fields(value: str) -> tuple[str, str]:
    """Para fechas sin hora (YYYY-MM-DD), devuelve (fecha, fechaT00:00:00)."""
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", str(value or "").strip())
    if not m:
        return _now_fields()
    date = m.group(1)
    return date, f"{date}T00:00:00"


def _parse_relative_date(text: Any) -> datetime | None:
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


def parse_gmt(value: str) -> datetime | None:
    """Parsea fecha GMT ISO 8601 a datetime UTC aware."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------

def build_http_session(retries: int = 2, retry_403: bool = False) -> requests.Session:
    sess = requests.Session()
    statuses: tuple[int, ...] = (408, 429, 500, 502, 503, 504)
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


def _get(
    sess: requests.Session, url: str, *, timeout: int = DEFAULT_TIMEOUT, **kwargs: Any
) -> requests.Response:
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
) -> dict[str, Any]:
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
        if excerpt_s and not (
            excerpt_s in content_s or (ex_core and content_s.startswith(ex_core))
        ):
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
        non_chile = (
            r"peru|argentina|australia|bolivia|brasil|mexico|"
            r"estados\s+unidos|canada|espana"
        )
        return bool(re.search(non_chile, folded))
    return bool(_NON_CHILE_RE.search(folded))


# --------------------------------------------------------------------------
# WordPress REST API utilities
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
    raw: dict[str, Any],
    *,
    source_id: str,
    source_name: str,
    is_listing: bool,
    extract_company: bool = False,
) -> dict[str, Any] | None:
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


def _wp_get_json(sess: requests.Session, url: str, params: dict[str, Any], label: str) -> Any:
    resp = _get(sess, url, params=params, headers={"Accept": "application/json, text/plain, */*"})
    if resp.status_code >= 400:
        raise SourceError(
            f"HTTP {resp.status_code} en {label}: {clean_html(resp.text)[:180]}"
        )
    try:
        return resp.json()
    except ValueError as exc:
        raise SourceError(f"respuesta no JSON en {label}: {clean_html(resp.text)[:120]}") from exc


def _fetch_wp_cpt(
    sess: requests.Session,
    *,
    base_url: str,
    rest_base: str,
    source_id: str,
    source_name: str,
    known_ids: set[str],
    per_page: int = 50,
    max_pages: int = 3,
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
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


# --------------------------------------------------------------------------
# JSON-LD JobPosting extraction (shared)
# --------------------------------------------------------------------------

def _fetch_jobposting_ld(soup: BeautifulSoup) -> dict[str, Any] | None:
    for sc in soup.find_all("script", type="application/ld+json"):
        raw = sc.string or sc.get_text() or ""
        if not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except Exception:
            continue
        objs: list[Any] = []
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


def _location_from_jobposting(obj: dict[str, Any]) -> str:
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


def _fetch_jobposting_detail(sess: requests.Session, link: str) -> dict[str, Any] | None:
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
    obj = _fetch_jobposting_ld(soup)
    if not obj:
        return None
    out: dict[str, Any] = {}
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
        if og and og.get("content"):  # type: ignore[union-attr]
            content = clean_html(og["content"])  # type: ignore[index]
            title = re.sub(r"\s*[|\-–—]\s*Chiletrabajos\s*$", "", content, flags=re.I)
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


# --------------------------------------------------------------------------
# Config helpers
# --------------------------------------------------------------------------

def _detail_cap(config: dict[str, Any], key: str, env_name: str, default: int = 8) -> int:
    raw = config.get(key)
    if raw in (None, ""):
        raw = os.getenv(env_name, str(default))
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        return default


# --------------------------------------------------------------------------
# Clasificación de candidatos para detalle (shared logic)
# --------------------------------------------------------------------------

# Palabras de entrada en búsqueda simple (el buscador trata las frases largas
# como coincidencia exacta y suelen dar 0 resultados; por eso una palabra).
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
    r"recursos?\s+humanos|rr\.?\s?hh|\bhr\b|contab|contador|auditor|finanz|administra|"
    r"marketing|publicidad|comercial|ventas?|vendedor|juridic|legal|abogad|derecho|"
    r"psicolog|prevencion|seguridad|guardia|vigilante|sostenibilidad|medio ambiente|"
    r"ambiental|analista de datos|analitica de datos|ciencia de datos|data analyst|"
    r"business intelligence|big data|formacion corporativa|liderazgo|capacitacion|"
    r"desarrollo organizacional|informatic|computacion|soporte ti|tecnologias de la "
    r"informacion|diseno grafico|gestion\s+documental|investigacion\s+de\s+mercado|"
    r"transformacion\s+digital|secretari|recepcion|call center|atencion al cliente|"
    r"reclutamiento|seleccion|asistente|comunicaciones|periodismo|cocin\w*|garzon\w*|"
    r"barista|gastronom|nutricion|veterinar|enfermer|kinesiolog|educacion|docencia|"
    r"geolog|arquitectur|logistic|adquisiciones|"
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


# --------------------------------------------------------------------------
# Minería hints para priorizar detalle
# --------------------------------------------------------------------------

_MINING_HINT_RE = re.compile(
    r"\b(?:miner\w*|minas?|codelco|collahuasi|escondida|pelambres|centinela|zaldivar|antucoya|"
    r"teck|kinross|anglo|lundin|sqm|albemarle|capstone|gold\s*fields|cmp|glencore|bhp|amsa|"
    r"pucobre|orica|enaex|ecometales|metso|sandvik|epiroc|weir|komatsu|finning|antofagasta\s+minerals|"
    r"faena|sernageomin|enami|wood|jri|ausenco|worley|hatch|bechtel|fluor|sgs|bureau\s+veritas|alkal)\b"
)


def _mining_hint(title: str, company: str = "") -> bool:
    return bool(_MINING_HINT_RE.search(fold(f"{title} {company}")))


# --------------------------------------------------------------------------
# BaseSource abstract class
# --------------------------------------------------------------------------

class BaseSource(ABC):
    """Clase base para fuentes de empleo."""

    def __init__(self, source_id: str, source_name: str, retry_403: bool = False):
        self.source_id = source_id
        self.source_name = source_name
        self.retry_403 = retry_403

    @abstractmethod
    def fetch(
        self,
        session: requests.Session,
        known_ids: set[str],
        config: dict[str, Any],
    ) -> list[dict[str, Any]]:
        pass

    def build_session(self) -> requests.Session:
        return build_http_session(retry_403=self.retry_403)
