"""Fuente 5: Computrabajo Chile (HTML; detalle JSON-LD solo para candidatos nuevos)."""

from __future__ import annotations

import hashlib
import re
from typing import Any

import requests
from bs4 import BeautifulSoup

from sources.base import (
    SourceError,
    _candidate_title_for_detail,
    _chile_tz,
    _date_only_fields,
    _detail_cap,
    _fetch_jobposting_ld,
    _fields_from_local,
    _get,
    _location_from_jobposting,
    _mining_hint,
    _now_fields,
    _parse_relative_date,
    clean_html,
    make_item,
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
    r"geolog|arquitectur|logistic|adquisiciones|compras|abastecimiento|operador|"
    r"mantenedor|mantencion|mantenimiento|tecnico|tecnica|muestrero|chofer|conductor|"
    r"repartidor|ayudante|auxiliar|aseo|bodega|soldador|soldadura|albanil|gasfiter|"
    r"carpinter|fresador|tornero|topograf|metalurg|human resources|accounting|finance|"
    r"marketing|sales|legal|communications|geology|logistics|procurement|administration|safety"
)
# Otras ingenierías/especialidades
_OTHER_ENGINEERING_LOCAL_RE = re.compile(
    r"mecanic|electric|electronic|quimic|industrial|estructural|geotecnic|geotechnical|"
    r"geomecanic|ambiental|obras civiles|construccion|automatizacion|instrumentacion|"
    r"telecomunicaciones|mecatronica|electromecanica"
)


def _fetch_computrabajo_detail(sess: requests.Session, link: str) -> dict[str, Any] | None:
    try:
        resp = _get(sess, link, timeout=20)
    except Exception:
        return None
    if resp.status_code >= 400:
        return None
    soup = BeautifulSoup(resp.text, "html.parser")
    out: dict[str, Any] = {}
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
            "[data-testid='job-description'], .description_offer, "
            ".box_description, .offer-description, article"
        )
        if el:
            out["description"] = clean_html(el.get_text(" ", strip=True))
    return out


def fetch_computrabajo(
    sess: requests.Session, known_ids: set[str], config: dict[str, Any]
) -> list[dict[str, Any]]:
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
    cards: dict[str, dict[str, Any]] = {}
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
            a = h.find("a", href=True) if h else None  # type: ignore[call-arg]
            if not a:
                continue
            txt = a.get_text(" ", strip=True).replace("Postulado", "").replace("Vista", "")  # type: ignore[union-attr]
            title = clean_html(txt)
            href = a.get("href", "")  # type: ignore[union-attr]
            if not href:
                continue
            link = href.split("#", 1)[0]  # type: ignore[union-attr]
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

    items: list[dict[str, Any]] = []
    details_done = 0
    enrich = bool(config.get("enrich", True))
    max_details = _detail_cap(config, "computrabajo_max_details", "COMPUTRABAJO_MAX_DETAILS", 8)
    detail_for: dict[str, dict[str, Any]] = {}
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
        detail_data: dict[str, Any] | None = detail_for.get(cid)
        if detail_data:
            title = detail_data.get("title") or title
            company = detail_data.get("company") or c["company"]
            location = detail_data.get("location") or c["location"]
            description = detail_data.get("description") or ""
            date_posted = detail_data.get("date_posted")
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
