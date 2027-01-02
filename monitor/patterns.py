"""Patrones regex centralizados para el clasificador determinista."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True)
class ClassifierPatterns:
    """Todos los patrones regex compilados para clasificación determinista."""

    # --- Ruido: "práctica" que NO significa práctica profesional ---
    NOISE_PATTERNS: ClassVar[list[str]] = [
        r"\b(?:mejores|buenas|malas|optimas|adecuadas|seguras|sostenibles|responsables|correctas)\s+practicas\b",
        r"\bpracticas?\s+(?:de\s+)?(?:gobierno|calidad|seguridad|bos|operacional(?:es)?|ambiental(?:es)?|sostenibles|eticas|responsables|contables|tributarias|comerciales|de\s+mercado|agricolas|mineras|auditoria|compliance|transparencia|datos|autocuidado|inclusion|diversidad|excelencia)\b",
        r"\b(?:experiencia|formacion|conocimientos?|aplicacion|ejercicio|actividad(?:es)?|trabajo|entrenamiento|clases?|cursos?|talleres?|charlas?|seminarios?|jornadas?|herramientas?|consejos?|ejemplos?|casos?|soluciones?|aspectos?|guias?|enfoque|componente|parte|destrezas?|habilidades?|capacidades?|competencias?)\s+practic[oa]s?\b",
        r"\b(?:llevar|lleve|pasar|poner en|en|a|desde)\s+la\s+practica\b",
        r"\bpractic[oa]s?\s+(?:docentes?|pedagogic[oa]s?|profesional\s+docente)\b",
        r"\bteoric[oa]s?\s+(?:y\s+)?practic[oa]s?\b",
        r"\bteorico[- ]practic[oa]s?\b",
        r"\bformacion\s+teorica\s+(?:y|o)\s+practica\b",
        r"\b(?:con|de)\s+practica\s+(?:en|para)\b",
        r"\bpracticas?\s+(?:de\s+)?(?:gestion|innovacion)\b",
        r"\b(?:jefes?|coordinador(?:a|es)?|supervisor(?:a|es)?|encargad[oa]s?|gerentes?|director(?:a|es)?|subgerentes?|analistas?|especialistas?|responsables?)\s+(?:de\s+|en\s+)?(?:practicas?|memorias?)\b",
        r"\bcon\s+[oy]\s+sin\s+experiencia(?:\s+(?:previa|laboral|en\s+mineria))?\b",
        r"\b(?:good|best)\s+practices?\b",
    ]

    # --- Simplificación de género ---
    GENDER_PAREN_RE: ClassVar[re.Pattern] = re.compile(r"\((?:a|o|e|as|os|es|or|ora)\)")
    GENDER_SLASH_RE: ClassVar[re.Pattern] = re.compile(r"\b([a-z]+?)/(?:a|o|e|as|os|es)\b")

    # --- Práctica / Memoria (desactivado pero se detecta para logging) ---
    PRACTICE_STRONG_RE: ClassVar[re.Pattern] = re.compile(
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
    PRACTICE_GENERIC_RE: ClassVar[re.Pattern] = re.compile(
        r"\bpractic(?:a|as|ante|antes)\b|\bmemorist|\bmemorias?\s+de\s+titulo"
    )
    LISTING_TITLE_PRACTICE_RE: ClassVar[re.Pattern] = re.compile(
        r"\bmemorias?\b|\bintern(?:ship)?s?\b"
    )
    PRACTICE_PROGRAM_RE: ClassVar[re.Pattern] = re.compile(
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

    # --- Señales de entrada (aprendiz/trainee/junior/graduado/sin experiencia) ---
    ENTRY_RE: ClassVar[re.Pattern] = re.compile(
        r"\b(?:"
        r"aprendiz|aprendices"
        r"|aprendizaje\s+profesional"
        r"|trainee|trainees"
        r"|junior|juniors"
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
    ENTRY_PROGRAM_STRONG_RE: ClassVar[re.Pattern] = re.compile(
        r"\b(?:"
        r"trainee|trainees|aprendiz|aprendices|aprendizaje\s+profesional"
        r"|programa\s+de\s+(?:graduados?|jovenes\s+profesionales|trainees?|aprendices?)"
        r"|graduate\s+(?:program(?:me)?|trainee|scheme)"
        r"|new\s+graduate\s+program"
        r"|graduate"
        r")\b"
    )
    LISTING_TITLE_ENTRY_RE: ClassVar[re.Pattern] = re.compile(r"\bjunior\b|\bgraduate\b")

    # --- Carreras mineras ---
    MINING_CAREER_RE: ClassVar[re.Pattern] = re.compile(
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

    GENERIC_MINING_CAREERS_RE: ClassVar[re.Pattern] = re.compile(
        r"\b(?:carreras?|ingenierias?|especialidades|profesiones)\s+"
        r"(?:vinculadas?|afines?|relacionadas?|ligadas?)[^.]{0,80}\bminer(?:ia|a)\b"
    )

    CAREER_LIST_MINING_RE: ClassVar[re.Pattern] = re.compile(
        r"(?:ingenierias?\s+civiles?|ingenieria\s+civil|especialidades)"
        r"[^.]{0,120}\bminas\b"
    )

    # --- Contexto minero (empresas, minerales, términos técnicos) ---
    MINING_CONTEXT_RE: ClassVar[re.Pattern] = re.compile(
        r"\b(?:mineria|miner[oa]s?|minas\b|mina|mining|mine|mineral(?:es|s)?|"
        r"faenas?\s+(?:mineras?|de\s+mineria)|cobre|litio|oro|plata|hierro|yodo|salitre|"
        r"relaves?|tailings|rajo|open\s*pit|lixiviacion|leaching|fundicion|smelter|metalurg\w*|"
        r"sernageomin|enami|codelco|collahuasi|escondida|pelambres|centinela|zaldivar|antucoya|teck|"
        r"kinross|anglo\s*american|lundin|sqm|albemarle|capstone|gold\s*fields|cmp|ausenco|"
        r"glencore|altonorte|bhp|amsa|quebrada\s+blanca|mantoverde|caserones|candelaria|salares\s+norte|"
        r"sierra\s+gorda|pucobre|ecometales|orica|enaex|"
        r"micromine|maptek|hexagon|dyno\s*nobel|maxam|minera\s+cruz|lomas\s+bayas|el\s+abra|"
        r"chuquicamata|radomiro\s+tomic|el\s+teniente|spence|cerro\s+colorado|andes\s+iron|dominga|"
        r"cantera)\b"
    )

    # --- Exclusiones: carreras/roles NO mineros ---
    NON_MINING_CAREER_RE: ClassVar[re.Pattern] = re.compile(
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
        r"dibujante|delineante|dibujo\s+tecnico|cadista|desarrollador|software|"
        r"full[ -]?stack|frontend|backend|devops|ciberseguridad|"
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

    NON_ENGINEERING_ROLE_RE: ClassVar[re.Pattern] = re.compile(
        r"(?:"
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

    NON_MINING_STUDY_RE: ClassVar[re.Pattern] = re.compile(
        r"\b(?:"
        r"ingenier(?:ia|o|a)\s+(?:(?:civil|comercial|industrial|de\s+ejecucion)\s+)?(?:en\s+|de\s+)?"
        r"(?:mecanic[oa]|electric[oa]|electronic[oa]|industrial|comercial|quimic[oa]|informatic[oa]|"
        r"geologic[oa]|geologia|ambiental|biomedic[oa]|estructural|transporte|civil\s+estructural|"
        r"automatizacion|instrumentacion|telecomunicaciones|mecatronica|electromecanica|"
        r"obras\s+civiles|construccion|geotecni\w*|geomecani\w*|topograf[oa]|metalurgic[oa]|"
        r"hidraulic[oa]|hidrolog\w*|agronom\w*|forestal|recursos\s+naturales)"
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

    # --- Señales auxiliares ---
    ENGINEERING_SIGNAL_RE: ClassVar[re.Pattern] = re.compile(
        r"(?:\bingenier(?:ia|ias|o|a|os|as)\b|\bing\.)"
    )

    SENIORITY_RE: ClassVar[re.Pattern] = re.compile(
        r"\b(?:senior|sr\.?|jefe|jefa|gerente|supervisor(?:a)?|especialista|lead|lider|"
        r"principal|coordinador(?:a)?|head|manager|superintendent)\b"
    )
    TITLE_SENIOR_RE: ClassVar[re.Pattern] = re.compile(r"\b(?:senior|ssr|sr)\b")

    OPENING_RE: ClassVar[re.Pattern] = re.compile(
        r"\b(?:abre|abren|abrio|abrieron|abierta|abiertas|abierto|abiertos|busca|buscan|buscando|"
        r"busquedas?|postula\w*|convocatori\w*|convocan|recluta\w*|lanza\w*|activa\w*|"
        r"ofrece\w*|vacantes?|cupos?|plazo|cierre|cierran|inscripcion|inscripciones|disponibles?|"
        r"hasta\s+el|recibe\s+postulaciones|buscamos)\b"
    )

    NEWS_ONLY_RE: ClassVar[re.Pattern] = re.compile(
        r"\b(?:incorpora\w*|recibi[oó]|recibe|inicia\w*|inici[oó]|forma\s+a|forman\s+a|capacita\s+a|"
        r"integra\s+a|suma\s+a|celebra\w*|recorren|visitan|concluye\w*|egresan|se\s+suman|"
        r"recibieron|ingresan|ingresaron|festejan)\b"
    )

    @classmethod
    def default(cls) -> ClassifierPatterns:
        return cls()

    def simplify_gender(self, folded: str) -> str:
        """Quita marcas de género como '(a)' o '/a' antes de aplicar las regex."""
        s = self.GENDER_PAREN_RE.sub("", folded)
        s = self.GENDER_SLASH_RE.sub(lambda m: m.group(1), s)
        return re.sub(r"\s+", " ", s).strip()

    def strip_practice_noise(self, folded: str) -> str:
        return self.NOISE_RE.sub(" ", folded)  # type: ignore[no-any-return]

    @property
    def NOISE_RE(self) -> re.Pattern:
        return re.compile("|".join(self.NOISE_PATTERNS))
