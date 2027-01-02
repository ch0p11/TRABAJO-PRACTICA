"""Fuente 9: Chiletrabajos (búsqueda HTML directa; detalle JSON-LD para candidatos)."""

from __future__ import annotations

import hashlib
import os
import re
from typing import Any

import requests
from bs4 import BeautifulSoup

from sources.base import (
    SourceError,
    _candidate_title_for_detail,
    _detail_cap,
    _fetch_jobposting_detail,
    _fields_from_local,
    _get,
    _is_foreign_location,
    _mining_hint,
    _now_fields,
    _parse_datetime_flexible,
    clean_html,
    make_item,
)

# Palabras de entrada en búsqueda simple (el buscador trata las frases largas
# como coincidencia exacta y suelen dar 0 resultados; por eso una palabra).
_CHILETRABAJOS_QUERIES = ["trainee", "aprendiz", "graduado", "junior"]
_CHILETRABAJOS_PAGE_SIZE = 30


def _chiletrabajos_card(card: Any) -> dict[str, Any] | None:
    a = card.select_one("h2.title a[href]") or card.find("a", href=re.compile(r"/trabajo/"))
    if not a or not a.get("href"):
        return None
    link = a["href"].strip()
    if link.startswith("/"):
        link = "https://www.chiletrabajos.cl" + link
    m_id = re.search(r"-(\d{5,})(?:$|[/?#])", link)
    if m_id:
        jid = m_id.group(1)
    else:
        jid = hashlib.sha1(link.encode("utf-8", errors="replace")).hexdigest()[:16]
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
    sess: requests.Session, known_ids: set[str], config: dict[str, Any]
) -> list[dict[str, Any]]:
    pages = config.get("chiletrabajos_pages") or os.getenv("CHILETRABAJOS_PAGES", "2")
    max_pages = max(1, int(pages))
    cards: dict[str, dict[str, Any]] = {}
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
            page_cards = [
                c
                for c in (_chiletrabajos_card(el) for el in soup.select("div.job-item"))
                if c
            ]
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

    items: list[dict[str, Any]] = []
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
