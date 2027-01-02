"""Clasificador determinista y con Gemini para oportunidades laborales."""

from __future__ import annotations

import json
import re
from typing import Any

from monitor.config import config
from monitor.patterns import ClassifierPatterns

# Prompt para Gemini
GEMINI_PROMPT = (
    "Eres un filtro de TRABAJO JUNIOR para un egresado de Ingeniería Civil en Minas "
    "/ Ingeniero de Minas en Chile.\n"
    "Recibirás una publicación de empleabilidad de un medio minero o un aviso "
    "de una bolsa de trabajo/portal de empleo.\n\n"
    "NO BUSCAMOS PRÁCTICAS NI MEMORIAS: el usuario ya encontró práctica. Cualquier "
    "aviso de práctica profesional, practicante, memoria de título o internship debe "
    "marcarse relevante=false (tipo \"ninguno\"), aunque sea de Ingeniería en Minas.\n\n"
    "REGLA DE ORO: el usuario quiere su PRIMER TRABAJO en CUALQUIER ÁREA de la "
    "minería, en un puesto de INGENIERÍA (idealmente Ingeniería Civil en Minas). No "
    "bastan \"minería\", \"aprendiz\" o \"sin experiencia\": el aviso debe ser un puesto "
    "o programa de ENTRADA para un perfil de ingeniería.\n\n"
    "Único tipo relevante: \"aprendiz\": puesto inicial aprendiz, trainee, junior, "
    "programa de graduados / graduate program, jóvenes profesionales, primer empleo "
    "o \"sin experiencia\", orientado a ingeniería (idealmente Ingeniería en Minas) en "
    "una empresa minera, de ingeniería/minería o proveedora del sector. Un programa "
    "genérico de aprendices de planta, operadores o técnicos NO cuenta.\n\n"
    "Marca relevante=false si:\n"
    "- Es práctica profesional, memoria, practicante, memorista o internship "
    "(búsqueda desactivada).\n"
    "- El puesto es operativo, técnico, de servicio u oficio, aunque mencione "
    "minería o \"sin experiencia\": guardia/vigilante/seguridad, operador, "
    "mantenedor/mecánico, técnico, muestreador, chofer/conductor, ayudante/"
    "auxiliar/peon, aseo, soldador, albañil, gasfiter, carpintero, bodeguero, etc.\n"
    "- Es un puesto de otra carrera/área (recursos humanos, formación/capacitación, "
    "marketing, ventas, comunicaciones, contabilidad/finanzas, administración, "
    "logística/compras, prevención de riesgos, geología, metalurgia, ambiente, "
    "datos/analítica/software, derecho, psicología, etc.) o de otra ingeniería "
    "(mecánica, eléctrica, electrónica, industrial, química, civil obras, "
    "estructural, hidráulica, geotecnia, automatización, telecomunicaciones...), "
    "SALVO que el aviso incluya también explícitamente la carrera de Ingeniería "
    "(Civil) en Minas.\n"
    "- Es una consultora/empresa genérica que lista \"ingeniería civil (industrial, "
    "minas, mecánica...)\" sin contexto minero propio: la palabra \"minas\" en una "
    "lista de carreras no basta si el aviso no es de minería.\n"
    "- Es una noticia sobre personas que YA ingresaron o fueron seleccionadas, en "
    "vez de una convocatoria abierta.\n"
    "- Es una guía, artículo, ranking, resumen de noticias, o una oferta para "
    "profesionales con experiencia o jefaturas/supervisión.\n"
    "- No hay información suficiente de que sea una oportunidad abierta y atingente "
    "al perfil.\n\n"
    "Responde SOLO un objeto JSON válido, sin markdown, con esta forma:\n"
    "{\"relevante\": true|false, \"tipo\": \"aprendiz\"|\"ninguno\",\n"
    " \"resumen\": \"máximo 2 frases en español: empresa, programa/cargo, requisito "
    "clave y plazo si aparece\",\n"
    " \"motivo\": \"breve justificación\"}\n"
    "Si relevant=false, usa tipo \"ninguno\" y resumen \"\"."
)


def _parse_json_object(raw: str) -> dict[str, Any] | None:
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


class ClassifierEngine:
    """Motor de clasificación determinista + opcional Gemini."""

    def __init__(self, patterns: ClassifierPatterns | None = None):
        self.patterns = patterns or ClassifierPatterns.default()
        self._gemini_client: object | None = None

    # ------------------------------------------------------------------
    # Utilidades de texto
    # ------------------------------------------------------------------
    def _fold(self, text: Any) -> str:
        from sources.base import fold
        return fold(text)

    def _simplify_gender(self, folded: str) -> str:
        return self.patterns.simplify_gender(folded)

    def _strip_practice_noise(self, folded: str) -> str:
        return self.patterns.strip_practice_noise(folded)

    def _clean_head(self, title: str, excerpt: str, meta: str) -> str:
        parts = [p for p in (title, excerpt, meta) if p]
        return self._simplify_gender(self._fold(" . ".join(parts)))

    # ------------------------------------------------------------------
    # Clasificación determinista
    # ------------------------------------------------------------------
    def deterministic_decision(self, post: dict[str, Any]) -> dict[str, Any]:
        """Clasificación sin LLM. Devuelve dict con relevante, tipo, resumen, motivo."""
        title = str(post.get("title") or "")
        excerpt = str(post.get("excerpt") or "")
        meta = str(post.get("meta") or "")
        company = str(post.get("company") or "")
        content = str(post.get("content") or "")
        text = str(post.get("text") or " ".join([title, excerpt, content, meta]))
        is_listing = bool(post.get("is_listing", False))

        f_text = self._simplify_gender(self._fold(text))
        f_head = self._clean_head(title, excerpt, meta)
        f_title = self._simplify_gender(self._fold(title))
        f_title_company = f"{f_title} . {self._simplify_gender(self._fold(company))}"

        clean_text = self._strip_practice_noise(f_text)
        clean_head = self._strip_practice_noise(f_head)
        clean_title = self._strip_practice_noise(f_title)

        title_senior = bool(self.patterns.TITLE_SENIOR_RE.search(clean_title))

        # Detección de práctica/memoria
        head_practice = bool(self.patterns.PRACTICE_GENERIC_RE.search(clean_head))
        if not head_practice and is_listing:
            if self.patterns.LISTING_TITLE_PRACTICE_RE.search(clean_title):
                head_practice = True
        text_practice = bool(self.patterns.PRACTICE_STRONG_RE.search(clean_text))
        if title_senior and not head_practice:
            text_practice = False
        practice_signal = head_practice or text_practice

        # Señales de entrada
        strong_entry = bool(self.patterns.ENTRY_PROGRAM_STRONG_RE.search(clean_head))
        entry_head = bool(self.patterns.ENTRY_RE.search(clean_head))
        title_entry = bool(is_listing and self.patterns.LISTING_TITLE_ENTRY_RE.search(clean_title))

        # Contexto minero (incluye empresa para bolsas de empleo)
        f_text_with_company = f_text + " " + self._simplify_gender(self._fold(company))
        pure_context = bool(self.patterns.MINING_CONTEXT_RE.search(f_text_with_company))
        title_has_mining_career = bool(self.patterns.MINING_CAREER_RE.search(f_title))
        strong_career = bool(self.patterns.MINING_CAREER_RE.search(f_text_with_company))
        generic_careers = bool(self.patterns.GENERIC_MINING_CAREERS_RE.search(f_text_with_company))
        career_list_mining = pure_context and bool(
            self.patterns.CAREER_LIST_MINING_RE.search(clean_text)
        )
        career = strong_career or career_list_mining
        mining_context = (
            pure_context or title_has_mining_career or strong_career or generic_careers
        )
        mining_title_company = bool(
            self.patterns.MINING_CONTEXT_RE.search(f_title_company)
            or title_has_mining_career
            or self.patterns.GENERIC_MINING_CAREERS_RE.search(f_title)
        )

        title_entry_ok = title_entry and mining_title_company
        entry_signal = entry_head or title_entry_ok
        if title_senior and not strong_entry:
            entry_signal = False
        elif entry_signal and not (strong_entry or title_entry_ok or career):
            if not (mining_title_company or career or generic_careers):
                entry_signal = False

        practice_program = bool(self.patterns.PRACTICE_PROGRAM_RE.search(clean_head)) or bool(
            self.patterns.PRACTICE_PROGRAM_RE.search(clean_title)
        )
        hard_non_engineering = bool(self.patterns.NON_ENGINEERING_ROLE_RE.search(clean_title))
        non_mining_role = hard_non_engineering or (
            bool(self.patterns.NON_MINING_CAREER_RE.search(f_title)) and not title_has_mining_career
        )
        other_study = (
            bool(self.patterns.NON_MINING_STUDY_RE.search(clean_head))
            or bool(self.patterns.NON_MINING_STUDY_RE.search(clean_text))
            or bool(
                self.patterns.NON_MINING_STUDY_RE.search(
                    self._simplify_gender(self._fold(company))
                )
            )
        )
        engineering_head = bool(self.patterns.ENGINEERING_SIGNAL_RE.search(clean_head))
        if is_listing:
            engineering_head = engineering_head or bool(
                self.patterns.ENGINEERING_SIGNAL_RE.search(clean_text)
            )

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
            news_only = bool(self.patterns.NEWS_ONLY_RE.search(clean_title)) and not bool(
                self.patterns.OPENING_RE.search(clean_title)
            )
            if news_only:
                out["motivo"] = "nota informativa (no es convocatoria abierta)"
                return out
            opening = bool(self.patterns.OPENING_RE.search(clean_head))
        else:
            opening = True

        # El usuario ya encontró práctica: las convocatorias de PRÁCTICA/MEMORIA
        # ya NO generan alerta (sus señales se siguen calculando para el log y para
        # no perder avisos mixtos, pero la única salida relevante es la de ENTRADA).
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

    # ------------------------------------------------------------------
    # Clasificación con Gemini (opcional)
    # ------------------------------------------------------------------
    def _get_gemini_client(self):
        if self._gemini_client is None:
            try:
                from google import genai
                self._gemini_client = genai.Client(api_key=config.gemini_api_key)
            except Exception:
                self._gemini_client = False
        return self._gemini_client

    def gemini_decision(self, post: dict[str, Any]) -> dict[str, Any] | None:
        """Clasifica y resume con Gemini. Devuelve None si falla (se usará el fallback)."""
        client = self._get_gemini_client()
        if not client:
            return None
        try:
            from google.genai import types
        except Exception:
            return None

        try:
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
                model=config.gemini_model,
                contents=user_msg,
                config=types.GenerateContentConfig(
                    system_instruction=GEMINI_PROMPT,
                    temperature=0,
                    response_mime_type="application/json",
                ),
            )
            obj = _parse_json_object(getattr(resp, "text", "") or "")
            if not obj:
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
        except Exception:
            return None

    # ------------------------------------------------------------------
    # Decisión final combinada
    # ------------------------------------------------------------------
    def decide(self, post: dict[str, Any], use_gemini: bool = True) -> dict[str, Any]:
        """Decisión final: determinista + opcional Gemini."""
        decision = self.deterministic_decision(post)

        if not decision["prefilter"]:
            return decision

        final: dict[str, Any] | None = None
        if use_gemini and config.gemini_enabled and config.gemini_api_key:
            gem = self.gemini_decision(post)
            if gem is not None:
                final = gem

        if final is None:
            final = {
                "relevante": decision["relevante"],
                "tipo": decision["tipo"],
                "resumen": (post.get("excerpt") or post.get("content") or "")[:400],
                "motivo": decision["motivo"],
                "prefilter": decision["prefilter"],
            }
        elif "prefilter" not in final:
            final["prefilter"] = decision["prefilter"]

        # Regla dura: el usuario ya tiene práctica, así que NUNCA se alerta
        # una práctica/memoria aunque Gemini la marque relevante.
        if final.get("relevante") and final.get("tipo") != "aprendiz":
            final = {
                "relevante": False,
                "tipo": "ninguno",
                "resumen": "",
                "motivo": "práctica/memoria desactivada: solo aprendiz/trainee/junior",
                "prefilter": False,
            }

        return final
