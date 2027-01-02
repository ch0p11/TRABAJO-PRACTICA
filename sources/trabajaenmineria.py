"""Fuente 3: TrabajaEnMineria.cl (agregador JSON: Chiletrabajos + portales de empresas)."""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Set

import requests

from sources.base import (
    SourceError,
    _get,
    _check_json_response,
    _fields_from_iso,
    _now_fields,
    _is_foreign_location,
    clean_html,
    make_item,
    _fetch_jobposting_detail,
    _detail_cap,
    _candidate_title_for_detail,
    _mining_hint,
    log,
)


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