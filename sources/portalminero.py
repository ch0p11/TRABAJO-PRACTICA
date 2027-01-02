"""Fuente 2: Portal Minero (API pública con token embebido en la página)."""

from __future__ import annotations

import re
from typing import Any

import requests

from sources.base import (
    SourceError,
    _check_json_response,
    _fields_from_local,
    _get,
    _is_foreign_location,
    _now_fields,
    _parse_datetime_flexible,
    clean_html,
    fold,
    make_item,
)


def fetch_portalminero(
    sess: requests.Session, known_ids: set[str], config: dict[str, Any]
) -> list[dict[str, Any]]:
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

    items: list[dict[str, Any]] = []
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
        location = ", ".join(
            str(x).strip()
            for x in location_parts
            if x and str(x).strip() not in ("None", "null")
        )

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
