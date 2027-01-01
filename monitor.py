#!/usr/bin/env python3
"""
Monitor multi-fuente de TRABAJO DE ENTRADA en minería (aprendiz, trainee,
junior, graduados, primer empleo y sin experiencia) para el perfil de
Ingeniería Civil en Minas → Telegram.

Versión: 1.2.0

Desde el 2026-12-31 el usuario ya tiene práctica, así que las búsquedas y
alertas de PRÁCTICA/MEMORIA están desactivadas: el monitor solo avisa de
oportunidades de trabajo junior/aprendiz/trainee orientadas a ingeniería de
minas (cualquier área de la minería).

Revisa Chile País Minero, Portal Minero, TrabajaEnMineria, Chiletrabajos,
FirstJob, Bolsa Nacional de Empleo (BNE), Computrabajo, Laborum,
Trabajando.com, LinkedIn, ConTuTalento y Conecta CEIM. Cada fuente está
aislada: si una falla, las demás siguen funcionando.

Criterio:
  - Aprendiz / trainee / junior / programa de graduados / primer empleo /
    sin experiencia en minería para un perfil de ingeniería (idealmente
    Ingeniería Civil en Minas). Se excluyen roles operativos/técnicos y otras
    carreras, salvo que el aviso incluya también la carrera de minas.

Uso:
  python monitor.py                 # revisión normal
  python monitor.py --dry-run       # no envía ni guarda estado
  python monitor.py --test          # envía un mensaje de prueba a Telegram
  python monitor.py --chat-id       # detecta tu chat_id (envía /start al bot)
  python monitor.py --reseed        # marca lo publicado como visto sin alertar

Variables de entorno (o archivo .env local):
  TELEGRAM_BOT_TOKEN   token del bot de BotFather (obligatorio para alertar)
  TELEGRAM_CHAT_ID     id del chat destino (si falta, se intenta detectar)
  GEMINI_API_KEY       opcional: mejora la clasificación y el resumen
  GEMINI_MODEL         opcional, por defecto gemini-2.5-flash
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse, urlunparse

import requests

# Funciones y registro de fuentes (módulo hermano sources.py).
from sources import (  # noqa: E402
    SOURCE_NAMES,
    SOURCES,
    SourceError,
    build_http_session,
    clean_html,
    fold,
)

# --------------------------------------------------------------------------
# Configuración
# --------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_STATE_FILE = SCRIPT_DIR / "state" / "seen.json"

FIRST_RUN_ALERT_DAYS = int(os.getenv("FIRST_RUN_ALERT_DAYS", "7"))
KEEP_SEEN = 15000
KEEP_ALERT_FINGERPRINTS = 8000
STATE_VERSION = 2

# Fuentes nuevas cuyo PRIMER barrido sí se revisa y alerta (a diferencia de la
# siembra silenciosa habitual para fuentes agregadas a un monitor con estado).
# Así el usuario recibe las ofertas de entrada vigentes al estrenar la fuente.
# Tras la primera corrida quedan en initialized_sources y el conjunto ya no
# cambia el comportamiento.
CATCHUP_SOURCES = {"chiletrabajos", "firstjob", "bne"}


def load_dotenv(path: Path) -> None:
    """Carga .env local sin sobrescribir variables ya definidas en el entorno."""
    if not path.exists():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


# Solo carga .env cuando se ejecuta como script principal o en local; en tests
# también es inofensivo (no sobreescribe variables de entorno existentes).
load_dotenv(SCRIPT_DIR / ".env")


def log(msg: str) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
    print(f"[{stamp}] {msg}", flush=True)


# --------------------------------------------------------------------------
# Reglas de clasificación (deterministas)
# --------------------------------------------------------------------------

# Frases donde "práctica" no significa práctica profesional / pasantía.
_NOISE_PATTERNS = [
    r"\b(?:mejores|buenas|malas|optimas|adecuadas|seguras|sostenibles|responsables|correctas)\s+practicas\b",
    r"\bpracticas?\s+(?:de\s+)?(?:gobierno|calidad|seguridad|bos|operacional(?:es)?|ambiental(?:es)?|sostenibles|eticas|responsables|contables|tributarias|comerciales|de\s+mercado|agricolas|mineras|auditoria|compliance|transparencia|datos|autocuidado|inclusion|diversidad|excelencia)\b",
    r"\b(?:experiencia|formacion|conocimientos?|aplicacion|ejercicio|actividad(?:es)?|trabajo|entrenamiento|clases?|cursos?|talleres?|charlas?|seminarios?|jornadas?|herramientas?|consejos?|ejemplos?|casos?|soluciones?|aspectos?|guias?|enfoque|componente|parte|destrezas?|habilidades?|capacidades?|competencias?)\s+practic[oa]s?\b",
    r"\b(?:llevar|lleve|pasar|poner en|en|a|desde)\s+la\s+practica\b",
    r"\bpractic[oa]s?\s+(?:docentes?|pedagogic[oa]s?|profesional\s+docente)\b",
    r"\bteoric[oa]s?\s+(?:y\s+)?practic[oa]s?\b",
    r"\bteorico[- ]practic[oa]s?\b",
    r"\bformacion\s+teorica\s+(?:y|o)\s+practica\b",
    r"\b(?:con|de)\s+practica\s+(?:en|para)\b",  # "práctica en terreno" genérica
    r"\bpracticas?\s+(?:de\s+)?(?:gestion|innovacion)\b",
    # Cargos que coordinan prácticas (no son una práctica en sí).
    r"\b(?:jefes?|coordinador(?:a|es)?|supervisor(?:a|es)?|encargad[oa]s?|gerentes?|director(?:a|es)?|subgerentes?|analistas?|especialistas?|responsables?)\s+(?:de\s+|en\s+)?(?:practicas?|memorias?)\b",
    r"\bcon\s+[oy]\s+sin\s+experiencia(?:\s+(?:previa|laboral|en\s+mineria))?\b",
    r"\b(?:good|best)\s+practices?\b",
]
_NOISE_RE = re.compile("|".join(_NOISE_PATTERNS))


def strip_practice_noise(folded: str) -> str:
    return _NOISE_RE.sub(" ", folded)


_GENDER_PAREN_RE = re.compile(r"\((?:a|o|e|as|os|es|or|ora)\)")
_GENDER_SLASH_RE = re.compile(r"\b([a-z]+?)/(?:a|o|e|as|os|es)\b")


def simplify_gender(folded: str) -> str:
    """Quita marcas de género como '(a)' o '/a' antes de aplicar las regex."""
    s = _GENDER_PAREN_RE.sub("", folded)
    s = _GENDER_SLASH_RE.sub(lambda m: m.group(1), s)
    return re.sub(r"\s+", " ", s).strip()


PRACTICE_STRONG_RE = re.compile(
    r"(?:"
    r"practicas?\s+(?:profesional(?:es)?|pagadas?|tecnicas?|de\s+verano|de\s+invierno|y\s+memorias?|20\d\d)"
    r"|(?:programa|convocatoria|convocatorias|proceso)\s+(?:de|a)\s+practicas?"
    r"|practicantes?"
    r"|memoristas?"
    r"|memorias?\s+de\s+titulo"
    r"|memorias?\s+(?:de\s+)?(?:ingenier[oa]s?|ingenieria)"
    r"|memorias?\s+(?:y\s+practicas?|20\d\d)"
    r"|practicas?\s+para\s+estudiantes?"
    r")"
)
PRACTICE_GENERIC_RE = re.compile(
    r"\bpractic(?:a|as|ante|antes)\b|\bmemorist|\bmemorias?\s+de\s+titulo"
)
# En avisos de bolsas de trabajo, "Memorias ..." o "Internship" en el título basta.
LISTING_TITLE_PRACTICE_RE = re.compile(r"\bmemorias?\b|\bintern(?:ship)?s?\b")
PRACTICE_PROGRAM_RE = re.compile(
    r"(?:"
    r"practicas?\s+(?:y\s+memorias?|profesional(?:es)?|pagadas?|de\s+verano|de\s+invierno)\b"
    r"|memorias?\s+(?:y\s+practicas?|profesional(?:es)?)\b"
    r"|programa\s+de\s+(?:practicas?|memorias?)(?:\s+(?:profesional(?:es)?|y\s+memorias?))?"
    r"|(?:convocatoria|proceso)\s+(?:de|a)\s+(?:practicas?|memorias?)"
    r"|practicas?\s+20\d\d\b"
    r"|memorias?\s+20\d\d\b"
    r"|memorias?\s+de\s+titulo"
    r"|memorias?\s+(?:de\s+)?(?:ingenier[oa]s?|ingenieria)"
    r"|estudiantes?\s+de\s+ingenieria\b"
    r"|ingenieria\s+de\s+cualquier\s+(?:especialidad|carrera)"
    r")"
)

ENTRY_RE = re.compile(
    r"\b(?:"
    r"aprendiz|aprendices"
    r"|aprendizaje\s+profesional"
    r"|trainee|trainees"
    r"|programa\s+de\s+(?:graduados?|jovenes\s+profesionales|trainees?|aprendices?)"
    r"|graduados?"
    r"|jovenes\s+profesionales"
    r"|sin\s+experiencia(?:\s+(?:previa|laboral|en\s+mineria))?"
    r"|no\s+requiere\s+experiencia"
    r"|no\s+se\s+(?:necesita|requiere)\s+experiencia"
    r"|experiencia\s+no\s+(?:es\s+)?requerida"
    r"|primer\s+empleo"
    r"|recien\s+(?:egresad|titulad)\w*"
    r"|entry[ -]?level"
    r"|new\s+graduate"
    r"|graduate\s+(?:program(?:me)?|trainee)"
    r"|graduate\s+(?:[a-z]+\s+){0,2}(?:engineer|scientist)"
    r")\b"
)
# Programas de entrada explícitos: permiten aceptar trainee/aprendiz incluso si
# el aviso está orientado a otra carrera técnica (ej.: trainee mantención).
ENTRY_PROGRAM_STRONG_RE = re.compile(
    r"\b(?:"
    r"trainee|trainees|aprendiz|aprendices|aprendizaje\s+profesional"
    r"|programa\s+de\s+(?:graduados?|jovenes\s+profesionales|trainees?|aprendices?)"
    r"|graduate\s+(?:program(?:me)?|trainee|scheme)"
    r"|new\s+graduate\s+program"
    r"|graduate"
    r")\b"
)
# Señales de entrada que solo se aceptan en el título de avisos de bolsas de trabajo.
# Ojo: "intern/internship" se considera práctica y el usuario desactivó esas alertas.
LISTING_TITLE_ENTRY_RE = re.compile(r"\bjunior\b|\bgraduate\b")


MINING_CAREER_RE = re.compile(
    r"(?:"
    r"ingenier(?:o|a|os|as|ia)\s+(?:(?:civil(?:es)?\s+)?(?:de\s+|en\s+)?(?:minas|mineria)|"
    r"de\s+ejecucion\s+en\s+(?:minas|mineria)|de\s+ejecucion\s+minera)"
    r"|ing\.?\s*(?:civil\s+)?(?:de\s+|en\s+)?(?:minas|mineria)"
    r"|ingenieria\s+civil\s+(?:en|de)\s+(?:[a-z/]+\s*(?:,\s*|y\s+|o\s+|e\s+)){0,6}(?:minas|mineria)\b"
    r"|mencion\s+(?:en\s+)?(?:minas|mineria)"
    r"|ejecucion\s+en\s+(?:minas|mineria)"
    r"|mining\s+engineer(?:ing)?"
    r")"
)

# "carreras vinculadas/afines/relacionadas/ligadas a la minería" (Codelco, etc.)
# dentro de una misma frase.
GENERIC_MINING_CAREERS_RE = re.compile(
    r"\b(?:carreras?|ingenierias?|especialidades|profesiones)\s+"
    r"(?:vinculadas?|afines?|relacionadas?|ligadas?)[^.]{0,80}\bminer(?:ia|a)\b"
)

# Listas de carreras que nombran explícitamente "Minas" (p. ej. "Ingeniería Civil
# (Minas, Mecánica, Eléctrica)" o "ingenierías civiles ...: minas, ..."). Solo
# cuentan como perfil minero si además hay contexto minero real en el aviso
# (ver deterministic_decision), para no aceptar listas genéricas de consultoras.
CAREER_LIST_MINING_RE = re.compile(
    r"(?:ingenierias?\s+civiles?|ingenieria\s+civil|especialidades)"
    r"[^.]{0,120}\bminas\b"
)

MINING_CONTEXT_RE = re.compile(
    # Ojo: "minas" a secas no cuenta como contexto minero (aparece en listas de
    # carreras). La carrera "ingeniería en minas" se detecta con MINING_CAREER_RE.
    r"\b(?:mineria|miner[oa]s?|mina|mining|mine|mineral(?:es|s)?|"
    r"faenas?\s+(?:mineras?|de\s+mineria)|cobre|litio|oro|plata|hierro|yodo|salitre|"
    r"relaves?|tailings|rajo|open\s*pit|lixiviacion|leaching|fundicion|smelter|metalurg\w*|"
    r"sernageomin|enami|codelco|collahuasi|escondida|pelambres|centinela|zaldivar|antucoya|teck|"
    # Ojo: proveedores de equipos (Finning, Komatsu, Weir, Metso, Sandvik,
    # Epiroc) no cuentan como contexto minero por sí solos: sus programas de
    # práctica suelen ser de mecánica/industrial. Si un aviso de esos proveedores
    # pide explícitamente Ingeniería en Minas, entra por MINING_CAREER_RE.
    r"kinross|anglo\s*american|lundin|sqm|albemarle|capstone|gold\s*fields|cmp|ausenco|"
    r"glencore|altonorte|bhp|amsa|quebrada\s+blanca|mantoverde|caserones|candelaria|salares\s+norte|"
    r"sierra\s+gorda|pucobre|ecometales|orica|enaex|"
    r"micromine|maptek|hexagon|dyno\s*nobel|maxam|minera\s+cruz|lomas\s+bayas|el\s+abra|"
    r"chuquicamata|radomiro\s+tomic|el\s+teniente|spence|cerro\s+colorado|andes\s+iron|dominga|"
    r"cantera)\b"
)

# Carreras, áreas y roles que NO corresponden al perfil objetivo cuando aparecen
# en el título (salvo que el título mencione explícitamente la carrera minera,
# como "Ingeniero de Permisos Junior (Ingeniero Civil en minas)").
# Cubre áreas administrativas/otras ingenierías y roles operativos o de servicio
# (guardias, operadores, mantenedores, técnicos, oficios, etc.).
NON_MINING_CAREER_RE = re.compile(
    r"\b(?:"
    r"recursos\s+humanos|reclutamiento|seleccion|compensaciones|gestion\s+de\s+personas|"
    r"gestion\s+del?\s+talento|desarrollo\s+organizacional|formacion\s+corporativa|liderazgo|"
    r"capacitacion|clima\s+laboral|nominas?|remuneraciones|beneficios|"
    r"human\s+resources|\bhr\b|rrhh|contab\w*|contador\w*|auditor\w*|finanz\w*|administra\w*|"
    r"marketing|publicidad|comercial(?:es)?|ventas?|vendedor\w*|"
    r"juridic\w*|legal|abogad\w*|derecho|psicolog\w*|prevencion\w*|seguridad|"
    r"sostenibilidad|medio\s+ambiente|ambiental\w*|"
    r"analista\s+de\s+datos|analitica\s+de\s+datos|ciencia\s+de\s+datos|data\s+analyst|"
    r"business\s+intelligence|inteligencia\s+de\s+negocios|big\s+data|machine\s+learning|"
    r"informatic\w*|computacion|soporte\s+ti|tecnologias?\s+de\s+la\s+informacion|"
    r"gestion\s+documental|transformacion\s+digital|"
    r"diseno\s+grafico|secretari\w*|recepcion\w*|call\s+center|atencion\s+al\s+cliente|"
    r"asistente|asuntos\s+publicos|relaciones\s+(?:publicas|institucionales)|asuntos\s+corporativos|"
    r"comunicaciones|periodismo|gastronom\w*|nutricion\w*|veterinari\w*|enfermer\w*|kinesiolog\w*|"
    r"educacion|docencia|geolog\w*|arquitectur\w*|agronom\w*|"
    r"geotecnic\w*|geotechnical|geomecanic\w*|topograf\w*|metalurg\w*|"
    r"mecanic\w*|electric\w*|electronic\w*|electromecanic\w*|quimic\w*|industrial(?:es)?|"
    r"estructural\w*|automatizacion|instrumentacion|telecomunicacion\w*|mecatronic\w*|"
    r"obras\s+civiles|construccion\w*|hormigon|concreto|"
    r"impermeabiliz\w*|albanil\w*|gasfiter\w*|carpinter\w*|encofrador\w*|armador\w*|montajista|"
    r"logistic\w*|adquisiciones|compras?|abastecimiento|bodega\w*|bodeguer\w*|"
    r"dibujante|delineante|dibujo\s+tecnico|cadista|desarrollador|software|full[ -]?stack|frontend|backend|devops|ciberseguridad|"
    # Roles operativos / de servicio / oficios: no son puestos de ingeniero.
    r"guardia(?:s)?|vigilante(?:s)?|agente\s+de\s+seguridad|"
    r"operador(?:a|es|as)?|mantenedor(?:a|es|as)?|mantencion|mantenimiento|"
    r"tecnic[oa]s?(?:\s*/\s*[ao])?\s+(?:(?:universitari[oa]s?|de\s+nivel\s+superior|"
    r"nivel\s+superior|superior|medio)\s+)?(?:en|de|especialista|electric\w*|mecanic\w*|mantencion\w*|"
    r"operacion\w*|miner\w*|metalurg\w*|quimic\w*|ambiental\w*|informatic\w*|logistic\w*|"
    r"admin\w*|prevencion\w*|seguridad\w*|construccion\w*|dibujo\w*|enfermer\w*|automotriz|industrial\w*)|"
    r"muestrer[oa]s?|chofer|conductor(?:a|es|as)?|repartidor\w*|"
    r"ayudante|auxiliar|peon|jornalero|aseador\w*|aseo|estibador\w*|"
    r"soldador\w*|soldadura|fresador\w*|tornero\w*|"
    r"accounting|finance|sales|communications|geology|logistics|"
    r"procurement|administration|environmental|safety"
    r")\b"
)

# Roles operativos, de servicio o de oficina que NUNCA son un puesto de
# ingeniero, aunque el título mencione una carrera minera (p. ej. "Secretaria
# Ingeniería en Minas" o "Guardia de Seguridad - Ingeniería en Minas"). Estos
# no se anulan por MINING_CAREER_RE.
NON_ENGINEERING_ROLE_RE = re.compile(
    r"(?:"
    # "Técnico/a ..." como rol al inicio del título ("Técnico Universitario en
    # Minas"). "Técnico en X" a mitad de título también lo cubre
    # NON_MINING_CAREER_RE. No bloquear "prácticas para técnicos y
    # universitarios" (rol en plural a mitad de frase, convocatoria amplia).
    r"^\s*tecnic[oa]s?(?:\s*/\s*[ao])?\b|"
    r"\b(?:guardia(?:s)?|vigilante(?:s)?|agente\s+de\s+seguridad|"
    r"operador(?:a|es|as)?|mantenedor(?:a|es|as)?|"
    r"muestrer[oa]s?|chofer|conductor(?:a|es|as)?|repartidor\w*|"
    r"ayudante|auxiliar|peon|jornalero|aseador\w*|estibador\w*|"
    r"soldador\w*|fresador\w*|tornero\w*|albanil\w*|gasfiter\w*|carpinter\w*|"
    r"secretari\w*|recepcion\w*|call\s+center|asistente|"
    r"contador\w*|administrativ\w*)"
    r"\b)"
)

# Otras carreras/áreas de estudio explícitas: si un aviso de práctica solo dice
# "estudiante de ingeniería" pero especifica una carrera ajena, no aplica.
# Se evalúa sobre el texto completo porque muchas listas de carreras (Finning,
# MindCo, Ausenco, Albemarle) aparecen en el cuerpo y no en el título/extracto.
# Una mención explícita a la carrera minera (MINING_CAREER_RE / CAREER_LIST_MINING_RE)
# tiene prioridad y permite avisos que listan varias carreras incluida Minas.
NON_MINING_STUDY_RE = re.compile(
    r"\b(?:"
    r"ingenier(?:ia|o|a)\s+(?:(?:civil|comercial|industrial|de\s+ejecucion)\s+)?(?:en\s+|de\s+)?"
    r"(?:mecanic[oa]|electric[oa]|electronic[oa]|industrial|comercial|quimic[oa]|informatic[oa]|"
    r"geologic[oa]|geologia|ambiental|biomedic[oa]|estructural|transporte|civil\s+estructural|"
    r"automatizacion|instrumentacion|telecomunicaciones|mecatronica|electromecanica|"
    r"obras\s+civiles|construccion|geotecni\w*|geomecani\w*|topograf[oa]|metalurgic[oa]|"
    r"hidraulic[oa]|hidrolog\w*|agronom\w*|forestal|recursos\s+naturales)"
    # Listas tipo "Ingeniería Civil, Mecánica, Metalúrgica, ..." o
    # "Ingeniería Civil (industrial, minas, mecánica, ...)".
    r"|ingenieria\s+civil\s*[\(,]\s*(?:mecanic|electric|electronic|industrial|comercial|"
    r"quimic|metalurg|geotecni|geomecani|ambiental|estructural|hidraul|hidrolog|construccion|"
    r"obras\s+civiles|informatic|computacion|biomedic|transporte|automatiz|telecom|mecatron|"
    r"electromecan|geolog)\w*"
    r"|tecnic[oa]\s+en\s+(?:prevencion|mecanic[oa]|electric[oa]|electronic[oa]|administracion|"
    r"contabilidad|logistica|enfermeria|construccion|obras\s+civiles|dibujo|delineacion|"
    r"mineria|operaciones\s+mineras|explotacion\s+minera|geomineria|metalurgia|"
    r"mantencion|mantenimiento|mecanica|automotriz|electricidad|quimica)"
    r"|area\s+de\s+(?:logistica|abastecimiento|adquisiciones)|logistica\s+y\s+abastecimiento"
    r"|prevencion\s+de\s+riesgos|prevencionista"
    r"|recursos\s+humanos|rrhh|\bhr\b|formacion\s+corporativa|liderazgo|capacitacion|"
    r"desarrollo\s+organizacional|gestion\s+de\s+personas|gestion\s+del?\s+talento|"
    r"analista\s+de\s+datos|analitica\s+de\s+datos|ciencia\s+de\s+datos|data\s+analyst|"
    r"business\s+intelligence|inteligencia\s+de\s+negocios|big\s+data|"
    r"geotecni\w*|geotechnical|geomecani\w*|topograf\w*|metalurg\w*|"
    r"administracion|contabilidad|auditoria|marketing|publicidad|derecho|psicologia|"
    r"periodismo|diseno\s+grafico|relaciones\s+publicas|gastronomia|enfermeria|"
    r"kinesiologia|nutricion|veterinaria|"
    r"liceo|ensenanza\s+media|educacion\s+media|(?:tercero|cuarto)\s+medio"
    r")\b"
)

# Señal de que el aviso apunta a un perfil de ingeniería (título/extracto).
ENGINEERING_SIGNAL_RE = re.compile(
    r"(?:\bingenier(?:ia|ias|o|a|os|as)\b|\bing\.)"
)

SENIORITY_RE = re.compile(
    r"\b(?:senior|sr\.?|jefe|jefa|gerente|supervisor(?:a)?|especialista|lead|lider|"
    r"principal|coordinador(?:a)?|head|manager|superintendent)\b"
)
# En el título: "Junior / Senior" o "Senior" no son oportunidades de entrada.
_TITLE_SENIOR_RE = re.compile(r"\b(?:senior|ssr|sr)\b")

OPENING_RE = re.compile(
    r"\b(?:abre|abren|abrio|abrieron|abierta|abiertas|abierto|abiertos|busca|buscan|buscando|"
    r"busquedas?|postula\w*|convocatori\w*|convocan|recluta\w*|lanza\w*|activa\w*|"
    r"ofrece\w*|vacantes?|cupos?|plazo|cierre|cierran|inscripcion|inscripciones|disponibles?|"
    r"hasta\s+el|recibe\s+postulaciones|buscamos)\b"
)

NEWS_ONLY_RE = re.compile(
    r"\b(?:incorpora\w*|recibi[oó]|recibe|inicia\w*|inici[oó]|forma\s+a|forman\s+a|capacita\s+a|"
    r"integra\s+a|suma\s+a|celebra\w*|recorren|visitan|concluye\w*|egresan|se\s+suman|"
    r"recibieron|ingresan|ingresaron|festejan)\b"
)

NOISE_NOTICE = "nota informativa (no es convocatoria abierta)"


def deterministic_decision(post: Dict[str, Any]) -> Dict[str, Any]:
    """Clasificación sin LLM. Devuelve dict con relevante, tipo, resumen, motivo.

    Para avisos de bolsas de trabajo (``is_listing=True``) se asume que son una
    convocatoria abierta (no se exige verbo de apertura ni se descartan como
    "nota informativa"). Para publicaciones de Chile País Minero se mantiene la
    exigencia de apertura en título/extracto.
    """
    title = str(post.get("title") or "")
    excerpt = str(post.get("excerpt") or "")
    meta = str(post.get("meta") or "")
    company = str(post.get("company") or "")
    text = str(post.get("text") or " ".join([title, excerpt, str(post.get("content") or ""), meta]))
    is_listing = bool(post.get("is_listing", False))

    f_text = simplify_gender(fold(text))
    f_head = simplify_gender(fold(" . ".join(part for part in (title, excerpt, meta) if part)))
    f_title = simplify_gender(fold(title))
    f_title_company = f"{f_title} . {simplify_gender(fold(company))}"

    clean_text = strip_practice_noise(f_text)
    clean_head = strip_practice_noise(f_head)
    clean_title = strip_practice_noise(f_title)

    title_senior = bool(_TITLE_SENIOR_RE.search(clean_title))

    head_practice = bool(PRACTICE_GENERIC_RE.search(clean_head))
    if not head_practice and is_listing and LISTING_TITLE_PRACTICE_RE.search(clean_title):
        # "Memoria de Ingeniero" / "Memorias 2027" en el título de un aviso.
        head_practice = True
    text_practice = bool(PRACTICE_STRONG_RE.search(clean_text))
    if title_senior and not head_practice:
        # Un cargo "Senior" no se vuelve práctica porque el cuerpo mencione
        # "prácticas" en otro contexto.
        text_practice = False
    practice_signal = head_practice or text_practice

    strong_entry = bool(ENTRY_PROGRAM_STRONG_RE.search(clean_head))
    entry_head = bool(ENTRY_RE.search(clean_head))
    title_entry = bool(is_listing and LISTING_TITLE_ENTRY_RE.search(clean_title))
    pure_context = bool(MINING_CONTEXT_RE.search(f_text))
    title_has_mining_career = bool(MINING_CAREER_RE.search(f_title))
    strong_career = bool(MINING_CAREER_RE.search(f_text))
    generic_careers = bool(GENERIC_MINING_CAREERS_RE.search(f_text))
    # "Minas" dentro de una lista de carreras solo cuenta si el aviso tiene
    # contexto minero real (minería, faena, empresa minera, etc.), no en una
    # consultora genérica que solo lista "ingeniería civil (industrial, minas...)".
    career_list_mining = pure_context and bool(CAREER_LIST_MINING_RE.search(clean_text))
    career = strong_career or career_list_mining
    mining_context = (
        pure_context or title_has_mining_career or strong_career or generic_careers
    )
    mining_title_company = bool(
        MINING_CONTEXT_RE.search(f_title_company)
        or title_has_mining_career
        or GENERIC_MINING_CAREERS_RE.search(f_title)
    )
    # "Ingeniero de Minas Junior" / "Ingeniero de Permisos Junior (Ingeniero Civil
    # en minas)" solo cuentan como señal de entrada si el título/empresa es minero.
    title_entry_ok = title_entry and mining_title_company
    entry_signal = entry_head or title_entry_ok
    if title_senior and not strong_entry:
        # "Junior / Senior", "Senior ...": no es oportunidad de entrada.
        entry_signal = False
    elif entry_signal and not (strong_entry or title_entry_ok or career):
        # Señales débiles ("sin experiencia", "recién titulado", etc.): exigir
        # vínculo minero en título/empresa o mención a carrera minera.
        if not (mining_title_company or career or generic_careers):
            entry_signal = False

    practice_program = bool(PRACTICE_PROGRAM_RE.search(clean_head)) or bool(
        PRACTICE_PROGRAM_RE.search(clean_title)
    )
    hard_non_engineering = bool(NON_ENGINEERING_ROLE_RE.search(clean_title))
    non_mining_role = hard_non_engineering or (
        bool(NON_MINING_CAREER_RE.search(f_title)) and not title_has_mining_career
    )
    other_study = (
        bool(NON_MINING_STUDY_RE.search(clean_head))
        or bool(NON_MINING_STUDY_RE.search(clean_text))
        or bool(NON_MINING_STUDY_RE.search(simplify_gender(fold(company))))
    )
    engineering_head = bool(ENGINEERING_SIGNAL_RE.search(clean_head))

    out = {
        "relevante": False,
        "tipo": "ninguno",
        "resumen": "",
        "motivo": "",
        "prefilter": False,
        "signals": {
            "practice": practice_signal,
            "entry": entry_signal,
            "career": career,
            "generic_careers": generic_careers,
            "mining": mining_context,
            "practice_program": practice_program,
            "non_mining_role": non_mining_role,
            "other_study": other_study,
            "title_career": title_has_mining_career,
            "engineering_head": engineering_head,
            "listing": is_listing,
        },
    }

    if not (practice_signal or entry_signal):
        out["motivo"] = "sin señal de aprendiz/trainee/junior ni de práctica/memoria"
        return out
    if not mining_context:
        out["motivo"] = "sin contexto minero"
        return out
    if non_mining_role:
        out["motivo"] = "carrera/área ajena al perfil minero"
        return out
    out["prefilter"] = True

    if not is_listing:
        news_only = bool(NEWS_ONLY_RE.search(clean_title)) and not bool(
            OPENING_RE.search(clean_title)
        )
        if news_only:
            out["motivo"] = NOISE_NOTICE
            return out
        opening = bool(OPENING_RE.search(clean_head))
    else:
        opening = True

    # El usuario ya encontró práctica: las convocatorias de PRÁCTICA/MEMORIA
    # ya NO generan alerta (sus señales se siguen calculando para el log y para
    # no perder avisos mixtos, pero la única salida relevante es la de ENTRADA).
    #
    # Entrada (aprendiz/trainee/junior/graduado/sin experiencia): debe apuntar
    # al perfil de ingeniero en minas (carrera mencionada, o perfil de
    # ingeniería sin carreras ajenas). No basta "sin experiencia" + minería:
    # guardias, operadores, mantenedores, aprendices técnicos y otras carreras
    # no aplican.
    entry_profile_ok = (
        career
        or generic_careers
        or (engineering_head and not other_study)
    )
    if entry_signal and mining_context and opening and entry_profile_ok:
        out.update(
            relevante=True,
            tipo="aprendiz",
            motivo="aprendiz/trainee/junior para perfil de ingeniería en minas",
        )
        return out

    if not opening:
        out["motivo"] = "parece noticia o artículo sin convocatoria abierta"
    elif entry_signal and mining_context and not entry_profile_ok:
        out["motivo"] = "aprendiz/trainee/junior no orientado a ingeniería en minas"
    elif practice_signal and not entry_signal:
        out["motivo"] = "práctica/memoria desactivada (solo aprendiz/trainee/junior)"
    else:
        out["motivo"] = "no cumple criterios"
    return out


# --------------------------------------------------------------------------
# Clasificación opcional con Gemini
# --------------------------------------------------------------------------

GEMINI_PROMPT = """Eres un filtro de TRABAJO JUNIOR para un egresado de Ingeniería Civil en Minas / Ingeniero de Minas en Chile.
Recibirás una publicación de empleabilidad de un medio minero o un aviso de una bolsa de trabajo/portal de empleo.

NO BUSCAMOS PRÁCTICAS NI MEMORIAS: el usuario ya encontró práctica. Cualquier aviso de práctica
profesional, practicante, memoria de título o internship debe marcarse relevante=false (tipo "ninguno"),
aunque sea de Ingeniería en Minas.

REGLA DE ORO: el usuario quiere su PRIMER TRABAJO en CUALQUIER ÁREA de la minería, en un puesto de
INGENIERÍA (idealmente Ingeniería Civil en Minas). No bastan "minería", "aprendiz" o "sin experiencia":
el aviso debe ser un puesto o programa de ENTRADA para un perfil de ingeniería.

Único tipo relevante: "aprendiz": puesto inicial aprendiz, trainee, junior, programa de graduados /
graduate program, jóvenes profesionales, primer empleo o "sin experiencia", orientado a ingeniería
(idealmente Ingeniería en Minas) en una empresa minera, de ingeniería/minería o proveedora del sector.
Un programa genérico de aprendices de planta, operadores o técnicos NO cuenta.

Marca relevante=false si:
- Es práctica profesional, memoria, practicante, memorista o internship (búsqueda desactivada).
- El puesto es operativo, técnico, de servicio u oficio, aunque mencione minería o "sin experiencia":
  guardia/vigilante/seguridad, operador, mantenedor/mecánico, técnico, muestreador, chofer/conductor,
  ayudante/auxiliar/peon, aseo, soldador, albañil, gasfiter, carpintero, bodeguero, etc.
- Es un puesto de otra carrera/área (recursos humanos, formación/capacitación, marketing, ventas,
  comunicaciones, contabilidad/finanzas, administración, logística/compras, prevención de riesgos,
  geología, metalurgia, ambiente, datos/analítica/software, derecho, psicología, etc.) o de otra
  ingeniería (mecánica, eléctrica, electrónica, industrial, química, civil obras, estructural, hidráulica,
  geotecnia, automatización, telecomunicaciones...), SALVO que el aviso incluya también explícitamente
  la carrera de Ingeniería (Civil) en Minas.
- Es una consultora/empresa genérica que lista "ingeniería civil (industrial, minas, mecánica...)" sin
  contexto minero propio: la palabra "minas" en una lista de carreras no basta si el aviso no es de minería.
- Es una noticia sobre personas que YA ingresaron o fueron seleccionadas, en vez de una convocatoria abierta.
- Es una guía, artículo, ranking, resumen de noticias, o una oferta para profesionales con experiencia
  o jefaturas/supervisión.
- No hay información suficiente de que sea una oportunidad abierta y atingente al perfil.

Responde SOLO un objeto JSON válido, sin markdown, con esta forma:
{"relevante": true|false, "tipo": "aprendiz"|"ninguno",
 "resumen": "máximo 2 frases en español: empresa, programa/cargo, requisito clave y plazo si aparece",
 "motivo": "breve justificación"}
Si relevant=false, usa tipo "ninguno" y resumen ""."""


def _parse_json_object(raw: str) -> Optional[Dict[str, Any]]:
    raw = (raw or "").strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.S | re.I).strip()
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    i, j = raw.find("{"), raw.rfind("}")
    if i != -1 and j > i:
        try:
            obj = json.loads(raw[i : j + 1])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def gemini_decision(post: Dict[str, Any], api_key: str, model: str) -> Optional[Dict[str, Any]]:
    """Clasifica y resume con Gemini. Devuelve None si falla (se usará el fallback)."""
    try:
        from google import genai
        from google.genai import types
    except Exception as exc:  # librería no instalada
        log(f"Gemini no disponible (import): {exc}")
        return None
    try:
        client = genai.Client(api_key=api_key)
        body = post["text"][:8000]
        user_msg = (
            f"Fuente: {post.get('source_name', '')}\n"
            f"Empresa: {post.get('company', '')}\n"
            f"Ubicación: {post.get('location', '')}\n"
            f"Título: {post['title']}\n"
            f"Fecha de publicación: {post.get('date_local', '')}\n"
            f"Enlace: {post.get('link', '')}\n"
            f"Texto: {body}"
        )
        resp = client.models.generate_content(
            model=model,
            contents=user_msg,
            config=types.GenerateContentConfig(
                system_instruction=GEMINI_PROMPT,
                temperature=0,
                response_mime_type="application/json",
            ),
        )
        obj = _parse_json_object(getattr(resp, "text", "") or "")
        if not obj:
            log("Gemini devolvió una respuesta no parseable; uso reglas deterministas")
            return None
        tipo = str(obj.get("tipo") or "ninguno").lower()
        if tipo not in ("practica", "aprendiz", "ninguno"):
            tipo = "ninguno"
        relevante = bool(obj.get("relevante")) and tipo != "ninguno"
        return {
            "relevante": relevante,
            "tipo": tipo if relevante else "ninguno",
            "resumen": str(obj.get("resumen") or "").strip()[:600],
            "motivo": str(obj.get("motivo") or "").strip()[:300],
        }
    except Exception as exc:
        log(f"Gemini falló ({type(exc).__name__}: {str(exc)[:200]}); uso reglas deterministas")
        return None


# --------------------------------------------------------------------------
# Fechas
# --------------------------------------------------------------------------

def parse_gmt(value: str) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


# --------------------------------------------------------------------------
# Telegram
# --------------------------------------------------------------------------

TG_API = "https://api.telegram.org/bot{token}/{method}"
TYPE_LABEL = {
    "practica": "🎓 Práctica / memoria (desactivado)",
    "aprendiz": "🧑‍🏭 Trabajo aprendiz / trainee / junior",
}


class TelegramError(RuntimeError):
    pass


def tg_call(token: str, method: str, payload: Dict[str, Any], timeout: int = 25) -> Dict[str, Any]:
    url = TG_API.format(token=token, method=method)
    last_exc: Optional[Exception] = None
    for attempt in range(3):
        try:
            resp = requests.post(url, json=payload, timeout=timeout)
            try:
                data = resp.json()
            except ValueError:
                raise TelegramError(f"Telegram HTTP {resp.status_code}")
            if data.get("ok"):
                return data
            retry_after = (data.get("parameters") or {}).get("retry_after")
            if resp.status_code == 429 and retry_after and attempt < 2:
                time.sleep(min(int(retry_after), 30) + 1)
                continue
            raise TelegramError(
                f"{data.get('error_code', resp.status_code)}: {data.get('description', 'error')}"
            )
        except TelegramError:
            raise
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise TelegramError(f"Error de red con Telegram: {last_exc}")


def detect_chat_id(token: str) -> Optional[Dict[str, Any]]:
    """Busca el último chat que le escribió al bot (getUpdates)."""
    try:
        data = tg_call(
            token,
            "getUpdates",
            {"timeout": 0, "allowed_updates": ["message", "edited_message", "channel_post"]},
            timeout=20,
        )
    except TelegramError as exc:
        log(f"No se pudo consultar getUpdates: {exc}")
        return None
    for upd in reversed(data.get("result") or []):
        for key in ("message", "edited_message", "channel_post"):
            msg = upd.get(key)
            if msg and msg.get("chat"):
                chat = msg["chat"]
                return {
                    "id": str(chat.get("id")),
                    "type": chat.get("type"),
                    "name": chat.get("title") or chat.get("first_name") or chat.get("username") or "",
                    "username": chat.get("username") or "",
                }
    return None


def _display_date(date_local: Any) -> str:
    fecha = str(date_local or "").strip().replace("T", " ")[:16].strip()
    if len(fecha) == 16 and fecha.endswith(" 00:00"):
        fecha = fecha[:10]
    return fecha


def format_alert(post: Dict[str, Any], decision: Dict[str, Any]) -> str:
    tipo = decision.get("tipo", "practica")
    etiqueta = TYPE_LABEL.get(tipo, "Oportunidad")
    resumen = (decision.get("resumen") or post.get("excerpt") or post.get("content") or "").strip()
    if len(resumen) > 500:
        resumen = resumen[:497].rstrip() + "…"
    fecha = _display_date(post.get("date_local", ""))
    fuente = str(post.get("source_name") or SOURCE_NAMES.get(str(post.get("source_id") or ""), ""))
    origin = str(post.get("origin") or "").strip()
    if origin and fold(origin) not in fold(fuente):
        fuente = f"{fuente} · {origin}" if fuente else origin
    lines = [
        "🚨 <b>Nueva oportunidad detectada</b>",
        etiqueta,
        "",
        f"📌 <b>{html.escape(str(post.get('title') or ''))}</b>",
    ]
    company = str(post.get("company") or "").strip()
    location = str(post.get("location") or "").strip()
    if company:
        lines.append(f"🏢 {html.escape(company)}")
    if location:
        lines.append(f"📍 {html.escape(location)}")
    if fecha:
        lines.append(f"🗓️ {html.escape(fecha)} hrs")
    if resumen:
        lines.append(f"📝 {html.escape(resumen)}")
    if fuente:
        lines.append(f"🏷️ Fuente: {html.escape(fuente)}")
    lines.append(f"🔗 {html.escape(str(post.get('link') or ''))}")
    return "\n".join(lines)


def send_telegram_message(token: str, chat_id: str, text: str) -> None:
    tg_call(
        token,
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        },
    )


# --------------------------------------------------------------------------
# Estado
# --------------------------------------------------------------------------

def empty_state() -> Dict[str, Any]:
    return {
        "version": STATE_VERSION,
        "seen": {},
        "initialized_sources": [],
        "alert_fingerprints": {},
        "startup_notified": False,
    }


def state_key(source_id: str, item_id: Any) -> str:
    return f"{source_id}:{item_id}"


def load_state(path: Path) -> Tuple[Dict[str, Any], bool]:
    """Devuelve (estado, existía). Migra el formato v1 (IDs numéricos de CMP) a v2."""
    if not path.exists():
        return empty_state(), False
    try:
        # utf-8-sig: tolera el BOM que agregan algunos editores/Windows.
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("estado inválido")
    except Exception as exc:
        log(f"Estado ilegible en {path} ({exc}); se reinicia")
        return empty_state(), False

    migrated = False
    raw_seen = data.get("seen")
    if not isinstance(raw_seen, dict):
        raw_seen = {}
    new_seen: Dict[str, str] = {}
    for k, v in raw_seen.items():
        ks = str(k)
        if ks.isdigit():
            # Estado v1: las claves numéricas eran publicaciones de Chile País Minero.
            new_seen[state_key("chilepaisminero", ks)] = str(v or "")
            migrated = True
        else:
            new_seen[ks] = str(v or "")
    if data.get("version") != STATE_VERSION:
        migrated = True
    data["version"] = STATE_VERSION
    data["seen"] = new_seen

    init = data.get("initialized_sources")
    if not isinstance(init, list):
        init = []
        migrated = True
    init_set = {str(x) for x in init if str(x) in SOURCE_NAMES}
    # Si hay claves vistas de una fuente conocida, se considera inicializada.
    for k in new_seen:
        sid = k.split(":", 1)[0]
        if sid in SOURCE_NAMES and sid not in init_set:
            init_set.add(sid)
            migrated = True
    if any(k.startswith("chilepaisminero:") for k in new_seen) and "chilepaisminero" not in init_set:
        init_set.add("chilepaisminero")
        migrated = True
    data["initialized_sources"] = sorted(init_set)

    fps = data.get("alert_fingerprints")
    if not isinstance(fps, dict):
        data["alert_fingerprints"] = {}
        if raw_seen:
            migrated = True
    data["startup_notified"] = bool(data.get("startup_notified", False))
    data["_migrated"] = migrated
    return data, True


def save_state(path: Path, state: Dict[str, Any]) -> None:
    state.pop("_migrated", None)
    state["version"] = STATE_VERSION
    seen: Dict[str, str] = state.get("seen", {})
    if len(seen) > KEEP_SEEN:
        ordered = sorted(seen.items(), key=lambda kv: kv[1] or "", reverse=True)[:KEEP_SEEN]
        state["seen"] = dict(ordered)
    fps: Dict[str, str] = state.get("alert_fingerprints", {})
    if len(fps) > KEEP_ALERT_FINGERPRINTS:
        ordered_fps = sorted(fps.items(), key=lambda kv: kv[1] or "", reverse=True)[
            :KEEP_ALERT_FINGERPRINTS
        ]
        state["alert_fingerprints"] = dict(ordered_fps)
    state["initialized_sources"] = sorted(set(state.get("initialized_sources") or []))
    state["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    tmp.replace(path)


# --------------------------------------------------------------------------
# Deduplicación entre fuentes
# --------------------------------------------------------------------------

_GENERIC_COMPANIES = {
    "confidencial",
    "empresa confidencial",
    "empresa confidencial",
    "importante empresa",
    "empresa lider",
    "reconocida empresa",
    "prestigiosa empresa",
}


def canonical_url(url: Any) -> str:
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        p = urlparse(raw)
        if p.scheme not in ("http", "https") or not p.netloc:
            return ""
        netloc = p.netloc.lower()
        if netloc.startswith("www."):
            netloc = netloc[4:]
        path = p.path.rstrip("/") or "/"
        return urlunparse((p.scheme.lower(), netloc, path, "", "", ""))
    except Exception:
        return ""


def _first_location_token(location: Any) -> str:
    folded = fold(location)
    if not folded:
        return ""
    return re.split(r"[,/|]", folded, maxsplit=1)[0].strip()


def alert_fingerprint_keys(item: Dict[str, Any]) -> List[str]:
    """Claves para no alertar dos veces el mismo aviso desde fuentes distintas."""
    keys: List[str] = []
    url = canonical_url(item.get("link"))
    if url:
        keys.append("u:" + hashlib.sha1(url.encode("utf-8")).hexdigest()[:20])
    title = fold(item.get("title"))
    company = fold(item.get("company"))
    location = _first_location_token(item.get("location"))
    if title and company:
        # "Finning – Memorias 2027 Chile" y "Memorias 2027 Chile" son el mismo aviso.
        comp_re = re.escape(company)
        title = re.sub(
            rf"^(?:{comp_re})\s*[-–—|:]\s*|\s*[-–—|:]\s*(?:{comp_re})$",
            "",
            title,
        ).strip()
    if title and company and len(title) >= 8 and company not in _GENERIC_COMPANIES:
        raw = "|".join([title, company, location])
        keys.append("t:" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20])
    return keys


# --------------------------------------------------------------------------
# Flujo principal
# --------------------------------------------------------------------------

def process(args: argparse.Namespace) -> int:
    token = os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN") or ""
    chat_id = os.getenv("TELEGRAM_CHAT_ID") or ""
    gemini_key = os.getenv("GEMINI_API_KEY") or ""
    gemini_model = os.getenv("GEMINI_MODEL") or "gemini-2.5-flash"
    state_path = Path(os.getenv("STATE_FILE", str(DEFAULT_STATE_FILE)))

    # --- modos auxiliares -------------------------------------------------
    if args.chat_id:
        if not token:
            log("Falta TELEGRAM_BOT_TOKEN")
            return 2
        log("Esperando un mensaje para el bot (envía /start o cualquier texto al bot en Telegram)...")
        deadline = time.time() + (args.wait or 120)
        while True:
            info = detect_chat_id(token)
            if info:
                print(f"TELEGRAM_CHAT_ID={info['id']}")
                print(
                    f"Chat: {info['name']} ({info['type']}) "
                    f"{('@' + info['username']) if info['username'] else ''}"
                )
                return 0
            if time.time() >= deadline:
                log("No llegó ningún mensaje al bot. Escríbele primero y vuelve a intentar.")
                return 1
            time.sleep(3)

    if args.test:
        if not token:
            log("Falta TELEGRAM_BOT_TOKEN; no se puede enviar la prueba")
            return 2
        if not chat_id:
            info = detect_chat_id(token)
            if info:
                chat_id = info["id"]
                log(f"TELEGRAM_CHAT_ID detectado automáticamente: {chat_id} ({info['name']})")
        if not chat_id:
            log("Falta TELEGRAM_CHAT_ID y no hay mensajes recientes al bot para detectarlo.")
            log("Envíale /start al bot en Telegram y vuelve a ejecutar, o define TELEGRAM_CHAT_ID.")
            return 1
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        ok_text = (
            "✅ <b>Prueba del monitor de trabajo junior en minería</b>\n\n"
            "Si recibes este mensaje, las alertas de trabajo aprendiz/trainee/junior "
            "para ingeniería de minas llegarán a este chat.\n"
            "(Las alertas de práctica y memoria están desactivadas.)\n"
            f"🕒 {now}"
        )
        try:
            send_telegram_message(token, chat_id, ok_text)
            log(f"Mensaje de prueba enviado a {chat_id}")
            return 0
        except TelegramError as exc:
            log(f"No se pudo enviar la prueba: {exc}")
            return 1

    # --- revisión normal --------------------------------------------------
    dry_run = bool(args.dry_run)
    state, existed = load_state(state_path)
    migrated = bool(state.pop("_migrated", False))
    seen: Dict[str, str] = state["seen"]
    initialized: Set[str] = set(state.get("initialized_sources") or [])
    alert_fps: Dict[str, str] = state.setdefault("alert_fingerprints", {})

    global_first_run = len(seen) == 0
    first_run = global_first_run
    cutoff = datetime.now(timezone.utc) - timedelta(days=FIRST_RUN_ALERT_DAYS)

    # IDs ya vistos por fuente (las claves son "fuente:id").
    known_by_source: Dict[str, Set[str]] = {sid: set() for sid in SOURCE_NAMES}
    for key in seen:
        if ":" in key:
            sid, iid = key.split(":", 1)
            if sid in known_by_source:
                known_by_source[sid].add(iid)

    if dry_run:
        log("MODO DRY-RUN: no se envía ni se guarda estado")
    if migrated:
        log("Estado migrado al formato multi-fuente v2")

    config = {
        "cmp_base_url": os.getenv("WP_BASE_URL", "https://chilepaisminero.com"),
        "cmp_category_slug": os.getenv("CATEGORY_SLUG", "trabajo-y-capacitacion"),
        "cmp_category_id": os.getenv("CMP_CATEGORY_ID", "100"),
        "computrabajo_max_details": os.getenv("COMPUTRABAJO_MAX_DETAILS", "8"),
        "linkedin_max_details": os.getenv("LINKEDIN_MAX_DETAILS", "8"),
        "trabajando_max_details": os.getenv("TRABAJANDO_MAX_DETAILS", "8"),
        "trabajaenmineria_max_details": os.getenv("TRABAJAENMINERIA_MAX_DETAILS", "8"),
        "chiletrabajos_max_details": os.getenv("CHILETRABAJOS_MAX_DETAILS", "8"),
        "firstjob_max_details": os.getenv("FIRSTJOB_MAX_DETAILS", "12"),
        "chiletrabajos_pages": os.getenv("CHILETRABAJOS_PAGES", "2"),
        "firstjob_pages": os.getenv("FIRSTJOB_PAGES", "2"),
        "bne_pages": os.getenv("BNE_PAGES", "2"),
    }

    sent = 0
    skipped_old_first_run = 0
    seeded_items = 0
    duplicates_skipped = 0
    total_new = 0
    ok_sources = 0
    failed_sources: List[str] = []
    changed = migrated
    dry_run_alert_keys: Set[str] = set()

    log(f"Revisando {len(SOURCES)} fuentes de oportunidades mineras...")
    for source in SOURCES:
        sid = source["id"]
        name = source["name"]
        source_initialized = sid in initialized
        # Fuente nueva en un monitor que ya tiene estado: por defecto se siembra
        # (marca visto sin alertar) para evitar una avalancha de avisos atrasados.
        # Las fuentes en CATCHUP_SOURCES sí revisan su primera carga (el usuario
        # pidió explícitamente más fuentes y oportunidades vigentes).
        seeding = bool(args.reseed) or (
            (not source_initialized)
            and not global_first_run
            and sid not in CATCHUP_SOURCES
        )

        try:
            sess = build_http_session(retries=2, retry_403=bool(source.get("retry_403")))
            src_config = dict(config)
            # Al sembrar una fuente nueva no hace falta pedir páginas de detalle.
            src_config["enrich"] = not seeding
            items = source["fetch"](sess, set(known_by_source.get(sid, set())), src_config)
        except SourceError as exc:
            failed_sources.append(name)
            log(f"ERROR fuente {name}: {exc}")
            continue
        except Exception as exc:  # cualquier fallo inesperado queda aislado
            failed_sources.append(name)
            log(f"ERROR inesperado en fuente {name} ({type(exc).__name__}): {str(exc)[:240]}")
            continue

        ok_sources += 1
        note = ""
        if seeding and items:
            note = " [primera vez: se marcan como vistos sin alertar]"
        elif not items:
            note = " [sin novedades]"
        log(f"Fuente {name}: {len(items)} aviso(s) nuevo(s){note}")

        if not source_initialized:
            initialized.add(sid)
            changed = True

        if seeding:
            for item in items:
                key = state_key(sid, item["id"])
                seen[key] = item.get("date_gmt") or item.get("date_local") or ""
                seeded_items += 1
                changed = True
            continue

        items.sort(key=lambda x: x.get("date_gmt") or x.get("date_local") or "")
        for item in items:
            key = state_key(sid, item["id"])
            if key in seen:
                continue
            total_new += 1

            if global_first_run:
                dt = parse_gmt(item.get("date_gmt") or "")
                if dt is None or dt < cutoff:
                    seen[key] = item.get("date_gmt") or item.get("date_local") or ""
                    changed = True
                    skipped_old_first_run += 1
                    continue

            decision = deterministic_decision(item)
            if not decision["prefilter"]:
                log(f"· [{sid}:{item['id']}] sin coincidencia: {item['title']} ({decision['motivo']})")
                seen[key] = item.get("date_gmt") or item.get("date_local") or ""
                changed = True
                continue

            final: Optional[Dict[str, Any]] = None
            if gemini_key and not args.no_gemini:
                gem = gemini_decision(item, gemini_key, gemini_model)
                if gem is not None:
                    final = gem
            if final is None:
                final = {
                    "relevante": decision["relevante"],
                    "tipo": decision["tipo"],
                    "resumen": (item.get("excerpt") or item.get("content") or "")[:400],
                    "motivo": decision["motivo"],
                }
            # Regla dura: el usuario ya tiene práctica, así que NUNCA se alerta
            # una práctica/memoria aunque Gemini la marque relevante.
            if final.get("relevante") and final.get("tipo") != "aprendiz":
                final = {
                    "relevante": False,
                    "tipo": "ninguno",
                    "resumen": "",
                    "motivo": "práctica/memoria desactivada: solo aprendiz/trainee/junior",
                }
            log(
                f"· [{sid}:{item['id']}] {'MATCH' if final['relevante'] else 'no'} "
                f"tipo={final.get('tipo')} | {item['title']} | {final.get('motivo')}"
            )

            if not final["relevante"]:
                seen[key] = item.get("date_gmt") or item.get("date_local") or ""
                changed = True
                continue

            if not final.get("resumen"):
                final["resumen"] = (item.get("excerpt") or item.get("content") or "")[:400]

            fp_keys = alert_fingerprint_keys(item)
            if any((fp in alert_fps) or (fp in dry_run_alert_keys) for fp in fp_keys):
                log(f"· [{sid}:{item['id']}] duplicado de una alerta previa; se omite: {item['title']}")
                duplicates_skipped += 1
                seen[key] = item.get("date_gmt") or item.get("date_local") or ""
                changed = True
                continue

            message = format_alert(item, final)

            if dry_run:
                print("\n--- ALERTA (dry-run) ---")
                print(message)
                print("--- fin alerta ---\n")
                sent += 1
                dry_run_alert_keys.update(fp_keys)
                continue

            if not token:
                log("Falta TELEGRAM_BOT_TOKEN; no se envía la alerta (se reintentará en la próxima corrida)")
                continue
            if not chat_id:
                info = detect_chat_id(token)
                if info:
                    chat_id = info["id"]
                    log(f"TELEGRAM_CHAT_ID detectado automáticamente: {chat_id} ({info['name']})")
            if not chat_id:
                log("Falta TELEGRAM_CHAT_ID; no se envía la alerta (se reintentará en la próxima corrida)")
                continue
            try:
                send_telegram_message(token, chat_id, message)
                log(f"Alerta enviada a Telegram: [{name}] {item['title']}")
                sent += 1
                seen[key] = item.get("date_gmt") or item.get("date_local") or ""
                changed = True
                now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                for fp in fp_keys:
                    alert_fps[fp] = now_iso
            except TelegramError as exc:
                log(f"No se pudo enviar la alerta de '{item['title']}': {exc} (se reintentará)")

    # Persistir las fuentes marcadas como inicializadas en esta corrida.
    state["initialized_sources"] = sorted(initialized)

    if ok_sources == 0:
        log("ERROR: ninguna fuente respondió; no se envió nada ni se modificó el estado")
        return 1

    if args.reseed:
        state["startup_notified"] = True
        changed = True
        if not dry_run:
            save_state(state_path, state)
        log(f"Re-seed: {seeded_items} avisos marcados como vistos (sin alertas)")
        return 0

    # Mensaje de bienvenida en el primer run con envío real
    if not dry_run and not args.no_start and token and chat_id:
        if first_run and not state.get("startup_notified"):
            try:
                send_telegram_message(
                    token,
                    chat_id,
                    "🟢 <b>Monitor de trabajo junior en minería activo</b>\n\n"
                    f"Revisaré varias veces por hora {len(SOURCES)} fuentes (portales de empleo, bolsas públicas y "
                    "medios mineros) y te avisaré cuando aparezcan trabajos de aprendiz, trainee, "
                    "junior, graduados o sin experiencia para el perfil de ingeniería civil de minas.\n"
                    "Las prácticas y memorias ya no se monitorean.\n"
                    f"⚠️ Revisión inicial: solo se alertan publicaciones de los últimos {FIRST_RUN_ALERT_DAYS} días.",
                )
                state["startup_notified"] = True
                changed = True
                log("Mensaje de bienvenida enviado a Telegram")
            except TelegramError as exc:
                log(f"No se pudo enviar el mensaje de bienvenida: {exc}")

    if not dry_run and changed:
        save_state(state_path, state)
        log(f"Estado guardado en {state_path}")

    failed_txt = f" | fuentes con error: {', '.join(failed_sources)}" if failed_sources else ""
    log(
        f"Listo. Fuentes OK: {ok_sources}/{len(SOURCES)} | Nuevos revisados: {total_new} | "
        f"alertas enviadas: {sent} | sembrados en fuentes nuevas: {seeded_items} | "
        f"duplicados omitidos: {duplicates_skipped} | antiguas omitidas en primer run: "
        f"{skipped_old_first_run}{failed_txt}"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Monitor multi-fuente de trabajo aprendiz/trainee/junior en minería → Telegram"
    )
    p.add_argument("--dry-run", action="store_true", help="no envía alertas ni guarda estado")
    p.add_argument("--test", action="store_true", help="envía un mensaje de prueba a Telegram")
    p.add_argument("--chat-id", action="store_true", help="detecta el chat_id a partir de mensajes al bot")
    p.add_argument("--wait", type=int, default=120, help="segundos de espera para --chat-id (def. 120)")
    p.add_argument("--reseed", action="store_true", help="marca lo publicado como visto sin alertar")
    p.add_argument("--no-gemini", action="store_true", help="no usar Gemini aunque haya GEMINI_API_KEY")
    p.add_argument("--no-start", action="store_true", help="no enviar el mensaje de bienvenida del primer run")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows
    except Exception:
        pass
    args = build_parser().parse_args(argv)
    try:
        return process(args)
    except KeyboardInterrupt:
        log("Interrumpido")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
