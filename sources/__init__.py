"""Fuentes de oportunidades laborales para el monitor.

Cada fuente expone ``fetch(sess, known_ids, config)`` y devuelve una lista de
avisos normalizados (solo los que no estaban en ``known_ids``). Un fallo en una
fuente lanza ``SourceError`` y el monitor lo aísla para seguir con las demás.

Todas las fuentes son públicas y no requieren login. Se privilegian APIs/JSON y
páginas HTML simples; si un sitio cambia o bloquea, esa fuente falla sola.
"""

from __future__ import annotations

from sources.base import (
    _COMPANY_STOP_RE,
    _ENTRY_LOCAL_RE,
    _MINING_CAREER_LOCAL_RE,
    _MINING_HINT_RE,
    _NON_CHILE_RE,
    _NON_ENGINEERING_LOCAL_RE,
    _OTHER_ENGINEERING_LOCAL_RE,
    WP_POST_FIELDS,
    SourceError,
    _candidate_title_for_detail,
    _check_json_response,
    _chile_tz,
    _company_from_title,
    _date_only_fields,
    _detail_cap,
    _fetch_jobposting_detail,
    _fetch_jobposting_ld,
    _fetch_wp_cpt,
    _fields_from_iso,
    _fields_from_local,
    _get,
    _is_foreign_location,
    _iso_utc,
    _location_from_jobposting,
    _mining_hint,
    _normalize_wp_post,
    _now_fields,
    _now_utc,
    _parse_datetime_flexible,
    _parse_relative_date,
    _wp_get_json,
    build_http_session,
    clean_html,
    fold,
    make_item,
    slugify,
)
from sources.bne import fetch_bne

# Importar todas las funciones fetch para registro
from sources.chilepaisminero import fetch_chilepaisminero
from sources.chiletrabajos import fetch_chiletrabajos
from sources.computrabajo import fetch_computrabajo
from sources.conectaceim import fetch_conectaceim
from sources.contutalento import fetch_contutalento
from sources.firstjob import fetch_firstjob
from sources.laborum import fetch_laborum
from sources.linkedin import fetch_linkedin
from sources.portalminero import fetch_portalminero
from sources.trabajaenmineria import fetch_trabajaenmineria
from sources.trabajando import fetch_trabajando

# Registro de fuentes (el orden importa solo para desempates de deduplicación)
SOURCES: list[dict] = [
    {
        "id": "chilepaisminero",
        "name": "Chile País Minero",
        "fetch": fetch_chilepaisminero,
        "retry_403": True,
    },
    {
        "id": "portalminero",
        "name": "Portal Minero",
        "fetch": fetch_portalminero,
        "retry_403": False,
    },
    {
        "id": "trabajaenmineria",
        "name": "TrabajaEnMineria",
        "fetch": fetch_trabajaenmineria,
        "retry_403": False,
    },
    {
        "id": "chiletrabajos",
        "name": "Chiletrabajos",
        "fetch": fetch_chiletrabajos,
        "retry_403": False,
    },
    {
        "id": "computrabajo",
        "name": "Computrabajo",
        "fetch": fetch_computrabajo,
        "retry_403": False,
    },
    {
        "id": "laborum",
        "name": "Laborum",
        "fetch": fetch_laborum,
        "retry_403": False,
    },
    {
        "id": "trabajando",
        "name": "Trabajando.com",
        "fetch": fetch_trabajando,
        "retry_403": False,
    },
    {
        "id": "linkedin",
        "name": "LinkedIn",
        "fetch": fetch_linkedin,
        "retry_403": False,
    },
    {
        "id": "firstjob",
        "name": "FirstJob",
        "fetch": fetch_firstjob,
        "retry_403": False,
    },
    {
        "id": "bne",
        "name": "Bolsa Nacional de Empleo",
        "fetch": fetch_bne,
        "retry_403": False,
    },
    {
        "id": "contutalento",
        "name": "ConTuTalento",
        "fetch": fetch_contutalento,
        "retry_403": False,
    },
    {
        "id": "conectaceim",
        "name": "Conecta CEIM",
        "fetch": fetch_conectaceim,
        "retry_403": False,
    },
]

SOURCES_BY_ID: dict[str, dict] = {s["id"]: s for s in SOURCES}
SOURCE_NAMES: dict[str, str] = {s["id"]: s["name"] for s in SOURCES}

__all__ = [
    "SOURCES",
    "SOURCES_BY_ID",
    "SOURCE_NAMES",
    "SourceError",
    "build_http_session",
    "clean_html",
    "fold",
    "make_item",
    "slugify",
    # Re-exportar utilidades para compatibilidad
    "_chile_tz",
    "_now_utc",
    "_iso_utc",
    "_fields_from_local",
    "_fields_from_iso",
    "_now_fields",
    "_parse_datetime_flexible",
    "_date_only_fields",
    "_parse_relative_date",
    "_is_foreign_location",
    "_NON_CHILE_RE",
    "_get",
    "_check_json_response",
    "WP_POST_FIELDS",
    "_COMPANY_STOP_RE",
    "_company_from_title",
    "_normalize_wp_post",
    "_wp_get_json",
    "_fetch_wp_cpt",
    "_fetch_jobposting_ld",
    "_location_from_jobposting",
    "_fetch_jobposting_detail",
    "_detail_cap",
    "_candidate_title_for_detail",
    "_mining_hint",
    "_MINING_HINT_RE",
    "_ENTRY_LOCAL_RE",
    "_MINING_CAREER_LOCAL_RE",
    "_NON_ENGINEERING_LOCAL_RE",
    "_OTHER_ENGINEERING_LOCAL_RE",
]
