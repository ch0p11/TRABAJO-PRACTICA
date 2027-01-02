"""Fuente 5: Computrabajo Chile (HTML; detalle JSON-LD solo para candidatos nuevos)."""

from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List, Optional, Set

import requests
from bs4 import BeautifulSoup

from sources.base import (
    SourceError,
    _get,
    _parse_datetime_flexible,
    _fields_from_local,
    _date_only_fields,
    _parse_relative_date,
    _is_foreign_location,
    _chile_tz,
    _now_fields,
    clean_html,
    make_item,
    _fetch_jobposting_ld,
    _location_from_jobposting,
    _detail_cap,
    _candidate_title_for_detail,
    _mining_hint,
    log,
)


# Palabras de entrada en búsqueda simple
_ENTRY_LOCAL_RE = re.compile(
    r"trainee|aprendiz|aprendices|sin experiencia|graduad|primer empleo|"
    r"recien|junior|entry[ -]?level|graduate"
)
# Carrera minera explícita en el título
_MINING_CAREER_LOCAL_RE = re.compile(
    r"ingenier\w*(?:\s*\([a-z]+\)|\s*/[a-z]+)?\s+(?:(?:civil(?:es)?|de\s+ejecucion)\s+)?"
    r"(?:de\s+|en\s+)?(?:minas|mineria)\b|\bmining\s+engineer\w*|\bmencion\s+(?:en\s+)?(?:minas|mineria)\b"
)
# Carreras/áreas ajenas a minería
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
# Otras ingenierías/especialidades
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


# Import fold from base
from sources.base import fold


def _fetch_computrabajo_detail(sess: requests.Session, link: str) -> Optional[Dict[str, Any]]:
    try:
        resp = _get(sess, link, timeout=20)
    except Exception:
        return None
    if resp.status_code >= 400:
        return None
    soup = BeautifulSoup(resp.text, "html.parser")
    out: Dict[str, Any] = {}
    obj = _fetch_jobposting_ld(soup)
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