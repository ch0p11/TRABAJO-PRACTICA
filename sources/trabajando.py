"""Fuente 7: Trabajando.com (Nuxt SSR: __NUXT_DATA__)."""

from __future__ import annotations

import json
from typing import Any

import requests
from bs4 import BeautifulSoup

from sources.base import (
    SourceError,
    _candidate_title_for_detail,
    _detail_cap,
    _fields_from_local,
    _get,
    _is_foreign_location,
    _mining_hint,
    _now_fields,
    _parse_datetime_flexible,
    clean_html,
    make_item,
    slugify,
)


def _resolve_nuxt(
    raw: list[Any],
    index: Any,
    memo: dict[int, Any] | None = None,
    depth: int = 0,
) -> Any:
    if not isinstance(index, int) or isinstance(index, bool) or index < 0 or index >= len(raw):
        return index
    if depth > 50:
        return None
    if memo is None:
        memo = {}
    if index in memo:
        return memo[index]
    val = raw[index]
    if isinstance(val, list):
        memo[index] = []
        out = [_resolve_nuxt(raw, x, memo, depth + 1) for x in val]
        # Sustituir el placeholder (también cubre referencias cíclicas sin explotar).
        memo[index] = out
        return out
    if isinstance(val, dict):
        memo[index] = {}
        out_dict: dict[str, Any] = {}
        memo[index] = out_dict
        for k, x in val.items():
            out_dict[k] = _resolve_nuxt(raw, x, memo, depth + 1)
        return out_dict
    memo[index] = val
    return val


def _fetch_trabajando_page(
    sess: requests.Session, landing: str, known_ids: set[str]
) -> tuple[list[dict[str, Any]], bool]:
    url = f"https://www.trabajando.cl/trabajo-{landing}"
    resp = _get(sess, url, timeout=30)
    if resp.status_code >= 400:
        raise SourceError(f"HTTP {resp.status_code} en {url}")
    soup = BeautifulSoup(resp.text, "html.parser")
    sc = soup.find("script", id="__NUXT_DATA__")
    if not sc or not (sc.string or sc.get_text()):  # type: ignore[union-attr]
        raise SourceError(f"sin __NUXT_DATA__ en {url}")
    try:
        raw = json.loads(sc.string or sc.get_text())  # type: ignore[union-attr]
    except ValueError as exc:
        raise SourceError(f"__NUXT_DATA__ inválido en {url}") from exc
    if not isinstance(raw, list):
        raise SourceError(f"formato inesperado en {url}")

    items: list[dict[str, Any]] = []
    seen_in_page: set[str] = set()
    for i, val in enumerate(raw):
        is_valid = (
            isinstance(val, dict)
            and "idOferta" in val
            and "nombreCargo" in val
            and "fechaPublicacion" in val
        )
        if not is_valid:
            continue
        job = _resolve_nuxt(raw, i, {}, 0)
        if not isinstance(job, dict):
            continue
        jid = str(job.get("idOferta") or "").strip()
        if not jid or jid in known_ids or jid in seen_in_page:
            continue
        seen_in_page.add(jid)
        title = clean_html(job.get("nombreCargo"))
        if not title:
            continue
        company = clean_html(job.get("nombreEmpresa"))
        location = clean_html(job.get("ubicacion"))
        descripcion = clean_html(job.get("descripcionOferta"))
        jornada = clean_html(job.get("nombreJornada"))
        extra = f"Jornada: {jornada}" if jornada else ""
        if _is_foreign_location(location):
            continue

        dt = _parse_datetime_flexible(job.get("fechaPublicacion"))
        if dt is not None:
            date_local, date_gmt = _fields_from_local(dt)
        else:
            date_local, date_gmt = _now_fields()

        slug = f"{jid}-{slugify(title)}" if slugify(title) else jid
        link = f"https://www.trabajando.cl/trabajo-{landing}/trabajo/{slug}"
        item = make_item(
            source_id="trabajando",
            source_name="Trabajando.com",
            item_id=jid,
            title=title,
            link=link,
            date_local=date_local,
            date_gmt=date_gmt,
            company=company,
            location=location,
            excerpt=descripcion[:500],
            content=descripcion,
            extra_text=extra,
            is_listing=True,
        )
        item["_landing"] = landing
        items.append(item)
    return items, True


def _fetch_trabajando_detail(sess: requests.Session, oid: str) -> dict[str, Any] | None:
    """Detalle JSON de una oferta (descripción completa, requisitos, carreras, slug)."""
    url = f"https://www.trabajando.cl/api/ofertas/{oid}"
    try:
        resp = _get(sess, url, timeout=20, headers={"Accept": "application/json"})
    except Exception:
        return None
    if resp.status_code >= 400:
        return None
    try:
        data = resp.json()
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _trabajando_location(data: dict[str, Any]) -> str:
    loc = data.get("ubicacion")
    if isinstance(loc, dict):
        parts = [loc.get("nombreComuna"), loc.get("nombreRegion"), loc.get("nombrePais")]
        return ", ".join(clean_html(x) for x in parts if clean_html(x))
    return clean_html(loc)


def fetch_trabajando(
    sess: requests.Session, known_ids: set[str], config: dict[str, Any]
) -> list[dict[str, Any]]:
    # Sin landing de práctica profesional (búsqueda desactivada).
    landings = ["mineria", "sin-experiencia"]
    items_by_id: dict[str, dict[str, Any]] = {}
    ok = 0
    errors: list[str] = []
    for landing in landings:
        try:
            page_items, _ = _fetch_trabajando_page(sess, landing, known_ids)
        except Exception as exc:
            errors.append(str(exc))
            continue
        ok += 1
        for it in page_items:
            items_by_id.setdefault(it["id"], it)
    if ok == 0:
        raise SourceError("; ".join(errors) or "no se pudo consultar Trabajando.com")

    enrich = bool(config.get("enrich", True))
    max_details = _detail_cap(config, "trabajando_max_details", "TRABAJANDO_MAX_DETAILS", 8)
    if enrich and max_details > 0:
        candidates = [
            it for it in items_by_id.values() if _candidate_title_for_detail(it["title"])
        ]
        candidates.sort(key=lambda it: 0 if _mining_hint(it["title"], it.get("company", "")) else 1)
        for it in candidates[:max_details]:
            data = _fetch_trabajando_detail(sess, it["id"])
            if not data:
                continue
            jid = it["id"]
            title = clean_html(data.get("nombreCargo")) or it["title"]
            company = clean_html(data.get("nombreEmpresaFantasia")) or it.get("company", "")
            location = _trabajando_location(data) or it.get("location", "")
            descripcion = clean_html(data.get("descripcionOferta"))
            requisitos = clean_html(data.get("requisitosMinimos"))
            carreras = data.get("carreras")
            carreras_txt = ""
            if isinstance(carreras, list):
                names = []
                for c in carreras:
                    if isinstance(c, dict):
                        n = clean_html(c.get("nombreCarrera") or c.get("nombre") or "")
                    else:
                        n = clean_html(c)
                    if n:
                        names.append(n)
                carreras_txt = ", ".join(dict.fromkeys(names))
            extras = []
            tipo_cargo = clean_html(data.get("nombreTipoCargo"))
            jornada = clean_html(data.get("nombreJornada"))
            experiencia = clean_html(data.get("nombreOperadorExperiencia"))
            if tipo_cargo:
                extras.append(f"Tipo de cargo: {tipo_cargo}")
            if jornada:
                extras.append(f"Jornada: {jornada}")
            if experiencia:
                extras.append(f"Experiencia: {experiencia}")
            if carreras_txt:
                extras.append(f"Carreras: {carreras_txt}")
            full = " ".join(x for x in (descripcion, requisitos) if x)
            landing = it.get("_landing") or "mineria"
            slug = str(data.get("slug") or "").strip()
            link = (
                f"https://www.trabajando.cl/trabajo-{landing}/trabajo/{slug}"
                if slug
                else it.get("link", "")
            )
            # La tarjeta suele traer hora exacta; el detalle solo fecha (dd/mm/yyyy).
            # Mantener la hora de la tarjeta si es el mismo día.
            date_local, date_gmt = it.get("date_local", ""), it.get("date_gmt", "")
            dt = _parse_datetime_flexible(data.get("fechaPublicacion"))
            if dt is not None:
                d_local, d_gmt = _fields_from_local(dt)
                if not date_local or str(date_local)[:10] != d_local[:10]:
                    date_local, date_gmt = d_local, d_gmt
            rebuilt = make_item(
                source_id="trabajando",
                source_name="Trabajando.com",
                item_id=jid,
                title=title,
                link=link,
                date_local=date_local,
                date_gmt=date_gmt,
                company=company,
                location=location,
                excerpt=full[:500],
                content=full,
                extra_text=" ".join(extras),
                is_listing=True,
            )
            rebuilt["_landing"] = landing
            items_by_id[jid] = rebuilt

    result: list[dict[str, Any]] = []
    for it in items_by_id.values():
        it.pop("_landing", None)
        result.append(it)
    return result
