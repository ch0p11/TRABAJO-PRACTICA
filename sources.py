#!/usr/bin/env python3
"""
Compatibilidad hacia atrás: sources.py legacy.
Re-exporta todo desde el nuevo paquete sources.
"""

from sources import (
    _COMPANY_STOP_RE,
    _ENTRY_LOCAL_RE,
    _MINING_CAREER_LOCAL_RE,
    _MINING_HINT_RE,
    _NON_CHILE_RE,
    _NON_ENGINEERING_LOCAL_RE,
    _OTHER_ENGINEERING_LOCAL_RE,
    SOURCE_NAMES,
    SOURCES,
    SOURCES_BY_ID,
    # WordPress
    WP_POST_FIELDS,
    SourceError,
    # Clasificación de candidatos
    _candidate_title_for_detail,
    _check_json_response,
    # Utilidades de fecha
    _chile_tz,
    _company_from_title,
    _date_only_fields,
    # Config helpers
    _detail_cap,
    _fetch_jobposting_detail,
    # JSON-LD
    _fetch_jobposting_ld,
    _fetch_wp_cpt,
    _fields_from_iso,
    _fields_from_local,
    # HTTP
    _get,
    # Utilidades de ubicación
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
    fetch_bne,
    # Funciones fetch individuales
    fetch_chilepaisminero,
    fetch_chiletrabajos,
    fetch_computrabajo,
    fetch_conectaceim,
    fetch_contutalento,
    fetch_firstjob,
    fetch_laborum,
    fetch_linkedin,
    fetch_portalminero,
    fetch_trabajaenmineria,
    fetch_trabajando,
    fold,
    make_item,
    slugify,
)


# Función log para compatibilidad
def log(msg: str) -> None:
    from datetime import datetime, timezone
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
    print(f"[{stamp}] {msg}", flush=True)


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
    "log",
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
    "fetch_chilepaisminero",
    "fetch_portalminero",
    "fetch_trabajaenmineria",
    "fetch_computrabajo",
    "fetch_laborum",
    "fetch_trabajando",
    "fetch_linkedin",
    "fetch_chiletrabajos",
    "fetch_firstjob",
    "fetch_bne",
    "fetch_contutalento",
    "fetch_conectaceim",
]
