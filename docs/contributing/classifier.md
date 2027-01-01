# Mejorar el Clasificador

El clasificador determinista (`deterministic_decision` en `monitor.py`) es el corazón del monitor. Aquí cómo mejorarlo de forma segura.

---

## 🎯 Objetivos del Clasificador

1. **Precisión > Recall**: Cero falsos positivos aceptables
2. **Explicable**: Cada decisión tiene `motivo` legible
3. **Mantenible**: Regex documentadas, casos de prueba claros
4. **Rápido**: < 1ms por aviso (sin IA)

---

## 🔧 Puntos de Extensión

### 1. Palabras Clave (via `config.yaml` - **Recomendado**)

```yaml
filters:
  keywords_include:
    - "mi_termino_entrada"
  keywords_exclude:
    - "mi_termino_ruido"
  target_careers:
    - "mi_carrera_objetivo"
```

> No toques código. Ver [Filtros Personalizados](../classification/custom-filters.md).

### 2. Regex Hardcodeadas (en `monitor.py`)

| Regex | Qué detecta | Cuidado al modificar |
|-------|-------------|---------------------|
| `ENTRY_RE` | Señales generales entrada | Muy probada; añade casos edge con tests |
| `ENTRY_PROGRAM_STRONG_RE` | Programas explícitos (trainee, graduados) | Prioridad alta; anula exclusiones de área |
| `MINING_CAREER_RE` | Carrera minera explícita | Crítica; cambios afectan todo |
| `CAREER_LIST_MINING_RE` | "Minas" en lista de carreras | Requiere `mining_context=True` |
| `MINING_CONTEXT_RE` | Contexto minero real (empresas, minerales) | Muy exhaustiva; 50+ términos |
| `NON_MINING_CAREER_RE` | Carreras/áreas ajenas en título | Amplia; quitar items aumenta FP |
| `NON_ENGINEERING_ROLE_RE` | Roles que nunca son ingeniería | Hard filter; muy conservador |
| `NON_MINING_STUDY_RE` | Carreras de estudio ajenas en texto | Se evalúa en todo el texto |
| `PRACTICE_STRONG_RE` | Prácticas/memorias (desactivadas) | No tocar salvo cambio de política |
| `NEWS_ONLY_RE` / `OPENING_RE` | Noticias vs convocatorias | Solo para fuentes no-listing |

---

## 🧪 Metodología de Cambios Seguros

### 1. Entiende el Caso Fallido

```bash
# 1. Reproduce con dry-run
python monitor.py --dry-run --no-gemini 2>&1 | grep -A 5 "Título problemático"

# 2. Analiza por qué falló
# Log muestra: "no tipo=ninguno | Título | motivo"
# Motivos comunes:
# - "sin señal de aprendiz/trainee/junior ni de práctica/memoria"
# - "sin contexto minero"
# - "carrera/área ajena al perfil minero"
# - "aprendiz/trainee/junior no orientado a ingeniería en minas"
# - "práctica/memoria desactivada: solo aprendiz/trainee/junior"
# - "parece noticia o artículo sin convocatoria abierta"
```

### 2. Crea Test Unitario ANTES de Cambiar

```python
# tests/test_classifier.py
def test_mi_nuevo_caso_edge():
    """Caso: 'Ingeniero Junior de Permisos (Ingeniero Civil en Minas)' - debe pasar."""
    from monitor import deterministic_decision
    
    post = {
        "title": "Ingeniero Junior de Permisos (Ingeniero Civil en Minas)",
        "company": "Consultora XYZ",
        "content": "Se busca ingeniero civil de minas para gestión de permisos...",
        "is_listing": True,
    }
    
    decision = deterministic_decision(post)
    assert decision["prefilter"] is True
    assert decision["relevante"] is True
    assert decision["tipo"] == "aprendiz"
    assert "ingeniería en minas" in decision["motivo"]
```

### 3. Haz el Cambio Mínimo

```python
# Ejemplo: Agregar "ingeniero de permisos" como señal de ingeniería
# EN monitor.py, cerca de ENGINEERING_SIGNAL_RE:

ENGINEERING_SIGNAL_RE = re.compile(
    r"(?:\bingenier(?:ia|ias|o|a|os|as)\b|\bing\.)"
    # NO agregues términos muy genéricos aquí
)

# MEJOR: Agregar a ENTRY_PROGRAM_STRONG_RE si es programa explícito
# O a MINING_CAREER_RE si es variante de carrera minera
# O confiar en que MINING_CAREER_RE ya captura "(Ingeniero Civil en Minas)"
```

### 4. Corre Tests

```bash
# Tests del clasificador
pytest tests/test_classifier.py -v

# Tests completos (incluye integración)
pytest tests/ -v
```

### 5. Valida con Dry-run Real

```bash
python monitor.py --dry-run --no-gemini 2>&1 | grep -E "(MATCH|no tipo)"

# Debe mostrar:
# · [fuente:id] MATCH tipo=aprendiz | Título | motivo
# Sin regresiones en casos que ya funcionaban
```

---

## 📊 Casos de Prueba de Referencia

El archivo `tests/test_classifier.py` debe cubrir:

```python
# tests/test_classifier.py
import pytest
from monitor import deterministic_decision

class TestEntrySignals:
    """Señales de entrada (aprendiz/trainee/junior/etc.)"""
    
    def test_trainee_explicit(self):
        post = {"title": "Trainee Ingeniero Minas", "is_listing": True, "company": "Codelco", "content": "..."}
        assert deterministic_decision(post)["prefilter"] is True
    
    def test_aprendiz_explicit(self):
        post = {"title": "Programa Aprendices Mina", "is_listing": True, "company": "BHP", "content": "..."}
        assert deterministic_decision(post)["prefilter"] is True
    
    def test_junior_in_listing(self):
        post = {"title": "Ingeniero Junior Mina", "is_listing": True, "company": "Antofagasta", "content": "..."}
        assert deterministic_decision(post)["prefilter"] is True
    
    def test_sin_experiencia(self):
        post = {"title": "Ingeniero Sin Experiencia Minas", "is_listing": True, "company": "Collahuasi", "content": "..."}
        assert deterministic_decision(post)["prefilter"] is True

class TestMiningCareer:
    """Detección de carrera minera"""
    
    def test_ingeniero_civil_minas_explicit(self):
        post = {"title": "Ingeniero Civil en Minas", "company": "Codelco", "content": "...", "is_listing": True}
        assert deterministic_decision(post)["signals"]["career"] is True
    
    def test_mencion_minas(self):
        post = {"title": "Ingeniero Civil (Mención Minas)", "company": "BHP", "content": "...", "is_listing": True}
        assert deterministic_decision(post)["signals"]["career"] is True
    
    def test_mining_engineer_english(self):
        post = {"title": "Mining Engineer Junior", "company": "Teck", "content": "...", "is_listing": True}
        assert deterministic_decision(post)["signals"]["career"] is True

class TestExclusions:
    """Exclusiones duras (nunca ingeniería)"""
    
    def test_operador_excluido(self):
        post = {"title": "Operador Cargador Frontal", "company": "Minera", "content": "...", "is_listing": True}
        assert deterministic_decision(post)["relevante"] is False
    
    def test_tecnico_excluido(self):
        post = {"title": "Técnico en Minas", "company": "Minera", "content": "...", "is_listing": True}
        assert deterministic_decision(post)["relevante"] is False
    
    def test_guardia_excluido(self):
        post = {"title": "Guardia Seguridad (Ingeniero Minas)", "company": "Empresa", "content": "...", "is_listing": True}
        assert deterministic_decision(post)["relevante"] is False

class TestPracticeDisabled:
    """Prácticas/memorias desactivadas"""
    
    def test_practica_profesional_desactivada(self):
        post = {"title": "Práctica Profesional Ingeniería Minas", "company": "Codelco", "content": "...", "is_listing": True}
        assert deterministic_decision(post)["relevante"] is False
    
    def test_memoria_titulo_desactivada(self):
        post = {"title": "Memoria de Título Ingeniero Minas", "company": "Universidad", "content": "...", "is_listing": True}
        assert deterministic_decision(post)["relevante"] is False

class TestNewsVsOpening:
    """Noticias vs convocatorias abiertas (solo fuentes no-listing)"""
    
    def test_noticia_incorpora_desactivada(self):
        post = {"title": "Codelco incorpora 50 nuevos ingenieros", "company": "Codelco", "content": "...", "is_listing": False}
        assert deterministic_decision(post)["relevante"] is False
    
    def test_convocatoria_abre_pasa(self):
        post = {"title": "Se abre convocatoria Ingeniero Junior Minas", "company": "Codelco", "content": "...", "is_listing": False}
        assert deterministic_decision(post)["prefilter"] is True
```

---

## 🐛 Debugging Avanzado

### Ver qué señales activó un aviso

```python
# debug_signals.py
from monitor import deterministic_decision, fold, simplify_gender, strip_practice_noise

post = {
    "title": "Tu título problemático",
    "company": "Empresa",
    "content": "Descripción completa...",
    "is_listing": True,
}

decision = deterministic_decision(post)
print("=== DECISIÓN ===")
for k, v in decision.items():
    print(f"{k}: {v}")

print("\n=== SEÑALES ===")
for k, v in decision["signals"].items():
    print(f"  {k}: {v}")

print("\n=== TEXTO PROCESADO ===")
text = " ".join(filter(None, [post.get("title"), post.get("company"), post.get("content")]))
f = simplify_gender(fold(text))
clean = strip_practice_noise(f)
print(f"Original: {text[:200]}")
print(f"Folded: {f[:200]}")
print(f"Clean: {clean[:200]}")
```

### Regex Tester Interactivo

```python
# En Python REPL
import re
from monitor import ENTRY_RE, MINING_CAREER_RE, NON_MINING_CAREER_RE, fold, simplify_gender

text = "Ingeniero Junior de Permisos (Ingeniero Civil en Minas)"
clean = strip_practice_noise(simplify_gender(fold(text)))

print("ENTRY_RE:", ENTRY_RE.findall(clean))
print("MINING_CAREER_RE:", MINING_CAREER_RE.findall(clean))
print("NON_MINING_CAREER_RE:", NON_MINING_CAREER_RE.findall(clean))
```

---

## 🚀 Mejoras Comunes (Ideas para PRs)

| Mejora | Esfuerzo | Impacto |
|--------|----------|---------|
| Detectar "ingeniero de proyectos minas" | Bajo | +Recall |
| Detectar "supervisor junior minas" | Bajo | +Recall |
| Mejorar `CAREER_LIST_MINING_RE` para listas complejas | Medio | +Precisión consultoras |
| Soporte multi-idioma (inglés/portugués para LinkedIn) | Medio | +Recall LinkedIn |
| Detección de "híbrido/remoto" como signal positivo | Bajo | +UX |
| Scoring numérico en vez de boolean (para ranking) | Alto | +Flexibilidad futura |

---

## 📝 Documentar Cambios

En `CHANGELOG.md` bajo `[Unreleased]`:

```markdown
### Changed
- **Clasificador**: Agregado "ingeniero de permisos" como variante de carrera minera en `MINING_CAREER_RE` (fixes #123)
- **Clasificador**: Mejorado `CAREER_LIST_MINING_RE` para capturar listas con "Minas" al final (fixes #124)
```

En `monitor.py` docstring: actualiza fecha y versión.

---

## ⚠️ Anti-Patrones (Qué NO Hacer)

| ❌ No hagas | ✅ Haz en su lugar |
|-------------|-------------------|
| Quitar términos de `NON_MINING_CAREER_RE` | Añadir a `target_careers` en config |
| Hacer regex más permisivas "por si acaso" | Añadir test case específico y ajustar mínimamente |
| Cambiar lógica de `deterministic_decision` sin tests | Añadir test que falle, luego fix |
| Confiar solo en Gemini para casos edge | Mejorar determinista; Gemini es fallback |
| Ignorar falsos negativos en dry-run | Investigar cada "no tipo=ninguno" sospechoso |