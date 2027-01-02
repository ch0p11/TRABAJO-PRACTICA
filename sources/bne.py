"""Fuente 11: Bolsa Nacional de Empleo (BNE, API pública del Estado)."""

from __future__ import annotations

import os
from typing import Any

import requests

from sources.base import (
    SourceError,
    _date_only_fields,
    _is_foreign_location,
    clean_html,
    make_item,
)

_BNE_QUERIES = ["trainee", "aprendiz", "junior", "graduado", "mineria", "minas"]
_BNE_PAGE_SIZE = 25


def fetch_bne(
    sess: requests.Session, known_ids: set[str], config: dict[str, Any]
) -> list[dict[str, Any]]:
    max_pages = max(1, int(config.get("bne_pages") or os.getenv("BNE_PAGES", "2")))
    api = "https://www.bne.cl/api/ofertas/busqueda"
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Referer": "https://www.bne.cl/buscar-empleo",
        "Origin": "https://www.bne.cl",
    }
    offers: dict[str, dict[str, Any]] = {}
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

    items: list[dict[str, Any]] = []
    for jid, o in offers.items():
        emp = o.get("empresario") if isinstance(o.get("empresario"), dict) else {}
        company = clean_html(emp.get("nombreComercial") or "")  # type: ignore[union-attr]
        region = o.get("region") if isinstance(o.get("region"), dict) else {}
        comuna = o.get("comuna") if isinstance(o.get("comuna"), dict) else {}
        # mypy doesn't narrow the type after isinstance check for TypedDict-like objects
        comuna_dict: dict = comuna if isinstance(comuna, dict) else {}
        region_dict: dict = region if isinstance(region, dict) else {}
        comuna_nombre = clean_html(comuna_dict.get("nombre"))
        region_nombre = clean_html(region_dict.get("nombre"))
        location = ", ".join(x for x in (comuna_nombre, region_nombre) if x)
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
