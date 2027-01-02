"""Fuente 10: FirstJob (portal de primer empleo/trainee/junior; HTML SSR)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Set

import requests
from bs4 import BeautifulSoup

from sources.base import (
    SourceError,
    _get,
    _now_fields,
    _is_foreign_location,
    clean_html,
    slugify,
    make_item,
    _detail_cap,
    _candidate_title_for_detail,
    _mining_hint,
    log,
)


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
                href = a["href"].split("?", 1)[0]  # type: ignore[union-attr]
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


import os