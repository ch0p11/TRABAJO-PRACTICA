"""Fuente 1: Chile País Minero (WordPress REST)."""

from __future__ import annotations

from typing import Any

import requests

from sources.base import (
    WP_POST_FIELDS,
    _normalize_wp_post,
    _wp_get_json,
    log,
)


def fetch_chilepaisminero(
    sess: requests.Session, known_ids: set[str], config: dict[str, Any]
) -> list[dict[str, Any]]:
    base = str(config.get("cmp_base_url") or "https://chilepaisminero.com").rstrip("/")
    category_slug = str(config.get("cmp_category_slug") or "trabajo-y-capacitacion")
    fallback_id = int(config.get("cmp_category_id") or 100)

    category_id = fallback_id
    try:
        cats = _wp_get_json(
            sess,
            f"{base}/wp-json/wp/v2/categories",
            {"slug": category_slug, "_fields": "id,slug,name,count"},
            f"{base}/wp-json/wp/v2/categories",
        )
        if isinstance(cats, list) and cats:
            category_id = int(cats[0]["id"])
        else:
            log(
                f"Chile País Minero: categoría '{category_slug}' no encontrada; "
                f"uso id {fallback_id}"
            )
    except Exception as exc:
        log(
            f"Chile País Minero: fallo al consultar categoría ({exc}); "
            f"uso id {fallback_id}"
        )

    items: list[dict[str, Any]] = []
    per_page = 50
    max_pages = 4
    for page in range(1, max_pages + 1):
        batch = _wp_get_json(
            sess,
            f"{base}/wp-json/wp/v2/posts",
            {
                "categories": category_id,
                "per_page": per_page,
                "page": page,
                "orderby": "date",
                "order": "desc",
                "_fields": WP_POST_FIELDS,
            },
            f"{base}/wp-json/wp/v2/posts (página {page})",
        )
        if not isinstance(batch, list) or not batch:
            break
        found_seen = False
        for raw in batch:
            item_id = str(raw.get("id", ""))
            if item_id in known_ids:
                found_seen = True
                break
            item = _normalize_wp_post(
                raw,
                source_id="chilepaisminero",
                source_name="Chile País Minero",
                is_listing=False,
            )
            if item:
                items.append(item)
        if found_seen or len(batch) < per_page:
            break
    return items
