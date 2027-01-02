"""Tests for the deterministic classifier (deterministic_decision)."""

from monitor import deterministic_decision


class TestEntrySignals:
    """Tests for entry-level job signals (aprendiz, trainee, junior, etc.)."""

    def test_trainee_explicit_in_title(self):
        post = {
            "title": "Trainee Ingeniero Minas",
            "company": "Codelco",
            "content": "Se busca trainee para programa de graduados...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["prefilter"] is True
        assert decision["signals"]["entry"] is True

    def test_aprendiz_explicit_in_title(self):
        post = {
            "title": "Programa Aprendices Mina",
            "company": "BHP",
            "content": "Programa de aprendices para ingenieros...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["prefilter"] is True
        assert decision["signals"]["entry"] is True

    def test_junior_in_listing_title(self):
        post = {
            "title": "Ingeniero Junior Mina",
            "company": "Antofagasta Minerals",
            "content": "Se busca ingeniero junior...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["prefilter"] is True
        assert decision["signals"]["entry"] is True

    def test_sin_experiencia_in_listing(self):
        post = {
            "title": "Ingeniero Sin Experiencia Minas",
            "company": "Collahuasi",
            "content": "Oportunidad sin experiencia previa...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["prefilter"] is True
        assert decision["signals"]["entry"] is True

    def test_graduado_program(self):
        post = {
            "title": "Programa Graduados 2027",
            "company": "Anglo American",
            "content": "Programa de graduados para ingenieros...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["prefilter"] is True
        assert decision["signals"]["entry"] is True


class TestMiningCareer:
    """Tests for mining career detection."""

    def test_ingeniero_civil_minas_explicit(self):
        post = {
            "title": "Ingeniero Civil en Minas",
            "company": "Codelco",
            "content": "Se requiere ingeniero civil en minas...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["signals"]["career"] is True

    def test_mencion_minas(self):
        post = {
            "title": "Ingeniero Civil (Mención Minas)",
            "company": "BHP",
            "content": "Ingeniero civil mención minas...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["signals"]["career"] is True

    def test_mining_engineer_english(self):
        post = {
            "title": "Mining Engineer Junior",
            "company": "Teck",
            "content": "Mining engineer position...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["signals"]["career"] is True

    def test_ejecucion_en_minas(self):
        post = {
            "title": "Ingeniero de Ejecución en Minas",
            "company": "Collahuasi",
            "content": "Ingeniero de ejecución en minas...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["signals"]["career"] is True


class TestExclusions:
    """Tests for hard exclusions (operational roles, other careers)."""

    def test_operador_excluded(self):
        post = {
            "title": "Trainee Operador Cargador Frontal",
            "company": "Minera",
            "content": "Se busca trainee operador de cargador frontal...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["relevante"] is False
        assert (
            "operador" in decision["motivo"].lower()
            or "carrera/área ajena" in decision["motivo"]
        )

    def test_tecnico_excluded(self):
        post = {
            "title": "Técnico en Minas",
            "company": "Minera",
            "content": "Técnico universitario en minas...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["relevante"] is False

    def test_guardia_excluded_even_with_mining_career(self):
        post = {
            "title": "Guardia Seguridad (Ingeniero Minas)",
            "company": "Empresa",
            "content": "Guardia de seguridad para minera...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["relevante"] is False
        assert decision["signals"]["non_mining_role"] is True

    def test_mantenedor_excluded(self):
        post = {
            "title": "Mantenedor Mecánico",
            "company": "Minera",
            "content": "Mantenedor mecánico para planta...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["relevante"] is False

    def test_chofer_excluded(self):
        post = {
            "title": "Chofer Camión Minero",
            "company": "Minera",
            "content": "Chofer para camión minero...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["relevante"] is False


class TestPracticeDisabled:
    """Tests for practice/memory alerts being disabled."""

    def test_practica_profesional_desactivada(self):
        post = {
            "title": "Práctica Profesional Ingeniería Minas",
            "company": "Codelco",
            "content": "Práctica profesional para estudiantes...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["relevante"] is False
        assert "práctica/memoria desactivada" in decision["motivo"]

    def test_memoria_titulo_desactivada(self):
        post = {
            "title": "Memoria de Título Ingeniero Minas",
            "company": "Universidad",
            "content": "Memoria de título para ingeniero...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["relevante"] is False
        assert "práctica/memoria desactivada" in decision["motivo"]

    def test_practicante_desactivado(self):
        post = {
            "title": "Practicante Ingeniería Minas",
            "company": "BHP",
            "content": "Buscamos practicante de ingeniería...",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["relevante"] is False
        assert "práctica/memoria desactivada" in decision["motivo"]


class TestNewsVsOpening:
    """Tests for news vs open convocatorias (only for non-listing sources)."""

    def test_noticia_incorpora_desactivada(self):
        post = {
            "title": "Codelco incorpora 50 nuevos ingenieros junior",
            "company": "Codelco",
            "content": "Codelco anunció la incorporación de ingenieros junior...",
            "is_listing": False,
        }
        decision = deterministic_decision(post)
        assert decision["relevante"] is False
        assert (
            "noticia" in decision["motivo"].lower()
            or "convocatoria" in decision["motivo"].lower()
        )

    def test_convocatoria_abre_pasa(self):
        post = {
            "title": "Se abre convocatoria Ingeniero Junior Minas",
            "company": "Codelco",
            "content": "Se abre la convocatoria para...",
            "is_listing": False,
        }
        decision = deterministic_decision(post)
        assert decision["prefilter"] is True


class TestRelevantMatches:
    """Tests for positive matches (relevant alerts)."""

    def test_junior_mining_engineer_relevant(self):
        post = {
            "title": "Ingeniero Junior Mina",
            "company": "Codelco",
            "content": (
                "Se busca ingeniero civil de minas para faena en Calama. "
                "Recién titulado o sin experiencia."
            ),
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["relevante"] is True
        assert decision["tipo"] == "aprendiz"
        assert "ingeniería en minas" in decision["motivo"]

    def test_trainee_mining_relevant(self):
        post = {
            "title": "Trainee Ingeniería Minas",
            "company": "BHP",
            "content": (
                "Programa trainee para ingenieros civiles de minas. "
                "Sin experiencia requerida."
            ),
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["relevante"] is True
        assert decision["tipo"] == "aprendiz"

    def test_aprendiz_mining_relevant(self):
        post = {
            "title": "Programa Aprendices Mina",
            "company": "Antofagasta Minerals",
            "content": "Programa de aprendices para ingenieros civiles de minas recién titulados.",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["relevante"] is True
        assert decision["tipo"] == "aprendiz"

    def test_sin_experiencia_mining_relevant(self):
        post = {
            "title": "Ingeniero Sin Experiencia Minas",
            "company": "Collahuasi",
            "content": "Ingeniero civil de minas sin experiencia. Faena en Antofagasta.",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["relevante"] is True
        assert decision["tipo"] == "aprendiz"

    def test_graduado_program_mining_relevant(self):
        post = {
            "title": "Programa Graduados 2027 Ingeniería Minas",
            "company": "Anglo American",
            "content": "Programa de graduados para ingenieros civiles de minas.",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["relevante"] is True
        assert decision["tipo"] == "aprendiz"


class TestConsultoraLists:
    """Tests for consulting companies listing multiple careers including mining."""

    def test_consultora_list_with_minas_rejected_without_context(self):
        """Consultora listing 'ingeniería civil (industrial, minas, mecánica)'
        without mining context should be rejected."""
        post = {
            "title": "Ingeniero Junior Proyectos",
            "company": "Consultora XYZ",
            "content": (
                "Se busca ingeniero civil (industrial, minas, mecánica, "
                "eléctrica) para proyectos varios."
            ),
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        # Should be rejected because no real mining context, just a list of careers
        assert decision["relevante"] is False

    def test_mining_company_with_career_list_accepted(self):
        """Mining company with career list including minas should be accepted."""
        post = {
            "title": "Ingeniero Junior Proyectos",
            "company": "Codelco",
            "content": "Se busca ingeniero civil (industrial, minas, mecánica) para faena.",
            "is_listing": True,
        }
        decision = deterministic_decision(post)
        assert decision["relevante"] is True
