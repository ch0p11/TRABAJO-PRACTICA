"""Fuente 8: LinkedIn (búsqueda pública de invitados; detalle solo para candidatos)."""

from __future__ import annotations

import hashlib
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple

import requests
from bs4 import BeautifulSoup

from sources.base import (
    SourceError,
    _get,
    _date_only_fields,
    _now_fields,
    _is_foreign_location,
    _fetch_jobposting_ld,
    _location_from_jobposting,
    clean_html,
    make_item,
    _detail_cap,
    _candidate_title_for_detail,
    _mining_hint,
    log,
)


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
    obj = _fetch_jobposting_ld(soup)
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
                params=params,  # type: ignore[arg-type]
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
            link = a["href"].split("?", 1)[0].strip()  # type: ignore[union-attr]
            urn = li.get("data-entity-urn") or ""
            m_urn = re.search(r"(\d+)$", urn)  # type: ignore[arg-type]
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