"""Fuente 6: Laborum Chile (API interna pública con header x-site-id)."""

from __future__ import annotations

import uuid
from typing import Any

import requests

from sources.base import (
    SourceError,
    _fields_from_local,
    _is_foreign_location,
    _now_fields,
    _parse_datetime_flexible,
    clean_html,
    make_item,
)


def fetch_laborum(
    sess: requests.Session, known_ids: set[str], config: dict[str, Any]
) -> list[dict[str, Any]]:
    api_url = "https://www.laborum.cl/api/avisos/searchV2"
    area = "mineria-petroleo-y-gas"
    # Solo trabajo de entrada; las búsquedas de práctica/memoria se quitaron
    # porque el usuario ya encontró práctica (2026-12-31).
    requests_spec: list[tuple[str, list[dict[str, str]], int]] = [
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

    raw_by_id: dict[str, dict[str, Any]] = {}
    ok_calls = 0
    last_error = ""
    for query, filtros, page_size in requests_spec:
        payload = {"filtros": filtros, "query": query, "internacional": False}
        params = {"pageSize": page_size, "page": 0, "sort": "RECIENTES"}
        try:
            resp = sess.post(api_url, params=params, json=payload, headers=headers, timeout=25)  # type: ignore[arg-type]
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

    items: list[dict[str, Any]] = []
    for rid, raw in raw_by_id.items():
        empresa = raw.get("empresa")
        if isinstance(empresa, dict):
            company = empresa.get("nombre") or empresa.get("name") or ""
        else:
            company = str(empresa or "")
        loc = raw.get("localizacion")
        if isinstance(loc, dict):
            location = loc.get("nombre") or loc.get("name")
            if not location:
                parts = [str(loc.get(k) or "") for k in ("comuna", "region", "pais") if loc.get(k)]
                location = ", ".join(parts)
        else:
            location = str(loc or "")
        if _is_foreign_location(location):
            continue

        date_raw = raw.get("fechaHoraPublicacion") or raw.get("fechaPublicacion")
        dt = _parse_datetime_flexible(date_raw)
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
