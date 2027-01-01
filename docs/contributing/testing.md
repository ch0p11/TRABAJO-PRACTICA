# Testing

Guía completa de testing: unitarios, integración, mocks, CI, cobertura.

---

## 🏗️ Estructura de Tests

```
tests/
├── conftest.py              # Fixtures compartidos
├── test_classifier.py       # deterministic_decision() - 50+ casos
├── test_sources.py          # fetch_*() con mocks HTTP
├── test_deduplication.py    # canonical_url, alert_fingerprint_keys
├── test_state.py            # load_state, save_state, migración v1→v2
├── test_config.py           # Carga config.yaml + env vars
└── test_integration.py      # Tests lentos (opcional, marked @pytest.mark.slow)
```

---

## 🎯 Tipos de Tests

### 1. Unitarios (Rápidos, Deterministas)

```python
# tests/test_classifier.py
from monitor import deterministic_decision

def test_junior_mining_job():
    post = {
        "title": "Ingeniero Junior Mina",
        "company": "Codelco",
        "content": "Se busca ingeniero civil de minas...",
        "is_listing": True,
    }
    decision = deterministic_decision(post)
    assert decision["relevante"] is True
    assert decision["tipo"] == "aprendiz"
```

```python
# tests/test_deduplication.py
from monitor import canonical_url, alert_fingerprint_keys

def test_canonical_url_strips_www_and_trailing_slash():
    assert canonical_url("https://www.ejemplo.cl/oferta/") == "https://ejemplo.cl/oferta"
    assert canonical_url("http://ejemplo.cl/oferta") == "http://ejemplo.cl/oferta"

def test_fingerprint_same_title_company():
    item1 = {"title": "Ingeniero Junior", "company": "Codelco", "location": "Calama", "link": "https://ejemplo.cl/1"}
    item2 = {"title": "Ingeniero Junior", "company": "Codelco", "location": "Antofagasta", "link": "https://otro.cl/2"}
    # Mismo título + empresa = mismo fingerprint (dedup cross-source)
    keys1 = alert_fingerprint_keys(item1)
    keys2 = alert_fingerprint_keys(item2)
    assert any(k in keys2 for k in keys1 if k.startswith("t:"))
```

### 2. Mocks HTTP (Fuentes)

```python
# tests/test_sources.py
import pytest
from unittest.mock import Mock
import requests
import json

from sources.chiletrabajos import fetch_chiletrabajos

@pytest.fixture
def mock_session():
    return Mock(spec=requests.Session)

def test_chiletrabajos_fetch_basic(mock_session):
    # HTML de listado
    list_html = '''
    <div class="job-item">
        <h2 class="title"><a href="/trabajo/12345">Ingeniero Junior Mina</a></h2>
        <h3 class="meta"><a href="/empresa/codelco">Codelco</a></h3>
        <h3 class="meta">Calama, Antofagasta</h3>
        <p class="description">Se busca ingeniero civil de minas...</p>
    </div>
    '''
    # HTML de detalle con JSON-LD
    detail_html = '''
    <script type="application/ld+json">
    {"@type":"JobPosting","title":"Ingeniero Junior Mina","description":"Descripción completa...",
     "hiringOrganization":{"@type":"Organization","name":"Codelco"},
     "jobLocation":{"@type":"Place","address":{"addressLocality":"Calama","addressRegion":"Antofagasta","addressCountry":"CL"}},
     "datePosted":"2027-01-15"}
    </script>
    '''
    
    mock_session.get.side_effect = [
        Mock(text=list_html, status_code=200),      # Listado
        Mock(text=detail_html, status_code=200),    # Detalle (enrich=True)
    ]
    
    items = fetch_chiletrabajos(mock_session, set(), {"enrich": True, "chiletrabajos_max_details": 1})
    
    assert len(items) == 1
    item = items[0]
    assert item["source_id"] == "chiletrabajos"
    assert item["title"] == "Ingeniero Junior Mina"
    assert "ingeniero civil de minas" in item["content"].lower()
    assert item["company"] == "Codelco"
    assert "Calama" in item["location"]
```

### 3. Tests de Estado

```python
# tests/test_state.py
import json
import tempfile
from pathlib import Path
from monitor import load_state, save_state, empty_state, STATE_VERSION

def test_load_state_creates_empty_if_not_exists():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "seen.json"
        state, existed = load_state(path)
        assert existed is False
        assert state == empty_state()

def test_save_and_load_roundtrip():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "seen.json"
        state = empty_state()
        state["seen"]["chilepaisminero:123"] = "2027-01-01T00:00:00"
        state["initialized_sources"] = ["chilepaisminero"]
        save_state(path, state)
        
        loaded, existed = load_state(path)
        assert existed is True
        assert loaded["seen"]["chilepaisminero:123"] == "2027-01-01T00:00:00"
        assert loaded["version"] == STATE_VERSION

def test_migration_v1_to_v2():
    """Estado v1 tenía claves numéricas (Chile País Minero). Debe migrar a 'fuente:id'."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "seen.json"
        # Estado v1 simulado
        v1_state = {
            "version": 1,
            "seen": {"123": "2027-01-01", "456": "2027-01-02"},
            "initialized_sources": [],
        }
        path.write_text(json.dumps(v1_state))
        
        loaded, _ = load_state(path)
        assert loaded["version"] == STATE_VERSION
        assert "chilepaisminero:123" in loaded["seen"]
        assert "chilepaisminero:456" in loaded["seen"]
        assert "chilepaisminero" in loaded["initialized_sources"]
```

### 4. Tests de Configuración

```python
# tests/test_config.py
import tempfile
from pathlib import Path
import yaml
from monitor import load_config  # Hipotética función

def test_config_yaml_loads_with_env_override(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("CHILETRABAJOS_MAX_DETAILS", "4")
    
    with tempfile.TemporaryDirectory() as tmp:
        config_path = Path(tmp) / "config.yaml"
        config_path.write_text("""
        telegram:
          bot_token: "${TELEGRAM_BOT_TOKEN}"
        sources:
          chiletrabajos:
            max_details: ${CHILETRABAJOS_MAX_DETAILS:-8}
        """)
        
        config = load_config(config_path)
        assert config["telegram"]["bot_token"] == "123:abc"
        assert config["sources"]["chiletrabajos"]["max_details"] == 4
```

---

## 🏃 Ejecutar Tests

```bash
# Todos los tests
pytest tests/ -v

# Solo unitarios (excluye slow/integration)
pytest tests/ -v -m "not slow"

# Con cobertura
pytest tests/ --cov=. --cov-report=term-missing --cov-report=html

# Test específico
pytest tests/test_classifier.py::test_junior_mining_job -v

# Con output en vivo (prints)
pytest tests/ -v -s

# Paralelo (requiere pytest-xdist)
pytest tests/ -n auto
```

### Marcadores

```python
# tests/test_integration.py
import pytest

@pytest.mark.slow
def test_full_monitor_dry_run():
    """Test de integración completo (lento, usa red real)."""
    import subprocess
    result = subprocess.run(
        ["python", "monitor.py", "--dry-run", "--no-gemini"],
        capture_output=True, text=True, timeout=120
    )
    assert result.returncode == 0
    assert "Fuentes OK:" in result.stdout
```

```bash
# Ejecutar solo lentos
pytest tests/ -v -m slow

# Excluir lentos (default en CI)
pytest tests/ -v -m "not slow"
```

---

## 🤖 CI/CD (GitHub Actions)

### Workflow CI (`.github/workflows/ci.yml`)

```yaml
test:
  name: Tests (pytest)
  runs-on: ubuntu-latest
  timeout-minutes: 15
  steps:
    - uses: actions/checkout@v4
    - uses: actions/setup-python@v5
      with:
        python-version: "3.12"
        cache: pip
    - run: pip install -r requirements.txt
    - run: pip install pytest pytest-cov
    - run: pytest tests/ -v --tb=short --cov=. --cov-report=term-missing
```

### Cobertura Mínima

```yaml
# En pyproject.toml / pytest.ini
[tool.pytest.ini_options]
addopts = "--cov=. --cov-fail-under=70"
```

> **Target realista:** 70-80% (código de fuentes tiene mucha lógica HTTP difícil de mockear 100%).

---

## 🧪 Test Data / Fixtures

### Fixtures Compartidos (`tests/conftest.py`)

```python
# tests/conftest.py
import pytest
from unittest.mock import Mock
import requests
import json

@pytest.fixture
def mock_session():
    """requests.Session mockeado para tests de fuentes."""
    return Mock(spec=requests.Session)

@pytest.fixture
def sample_jobposting_ld():
    """JSON-LD JobPosting típico para tests de detalle."""
    return {
        "@context": "https://schema.org",
        "@type": "JobPosting",
        "title": "Ingeniero Junior Mina",
        "description": "Se busca ingeniero civil de minas para faena...",
        "hiringOrganization": {"@type": "Organization", "name": "Codelco"},
        "jobLocation": {
            "@type": "Place",
            "address": {
                "addressLocality": "Calama",
                "addressRegion": "Antofagasta",
                "addressCountry": "CL"
            }
        },
        "datePosted": "2027-01-15",
    }

@pytest.fixture
def sample_post_minimal():
    """Aviso mínimo para tests de clasificador."""
    return {
        "title": "Ingeniero Junior Mina",
        "company": "Codelco",
        "content": "Se busca ingeniero civil de minas...",
        "is_listing": True,
    }

@pytest.fixture(autouse=True)
def reset_singletons():
    """Limpia estado global entre tests (si hay singletons)."""
    yield
    # Cleanup si necesario
```

---

## 📝 Convenciones de Testing

### Nomenclatura

| Patrón | Ejemplo |
|--------|---------|
| Archivos | `test_<modulo>.py` |
| Clases | `Test<Clase/Funcionalidad>` |
| Funciones | `test_<qué_prueba>_<condición>_<resultado_esperado>` |
| Fixtures | `snake_case` descriptivo |

### Ejemplos de Nombres

```python
# ✅ Buenos
def test_deterministic_decision_returns_relevant_for_junior_mining():
    ...

def test_fetch_chiletrabajos_returns_empty_when_no_new_items(mock_session):
    ...

def test_canonical_url_normalizes_www_and_trailing_slash():
    ...

# ❌ Malos
def test_1():
    ...

def test_classifier():
    ...

def test_fetch():
    ...
```

### Assertions

```python
# ✅ Específicos y legibles
assert decision["relevante"] is True
assert decision["tipo"] == "aprendiz"
assert "ingeniería en minas" in decision["motivo"]
assert len(items) == 1
assert item["source_id"] == "chiletrabajos"

# ❌ Genéricos
assert decision  # Qué significa?
assert len(items) > 0  # Cuántos?
assert item  # Qué campos?
```

---

## 🐛 Debugging Tests Fallidos

### Verbosidad

```bash
# Más detalle
pytest tests/test_classifier.py::test_case -v -s --tb=long

# Solo el test fallado
pytest tests/ -x --tb=short

# Con pdb en fallo
pytest tests/ --pdb
```

### Logs en Tests

```python
def test_with_logs(caplog):
    import logging
    caplog.set_level(logging.DEBUG)
    
    # Tu test
    result = my_function()
    
    # Verifica logs
    assert "Fuente Chiletrabajos:" in caplog.text
    assert "MATCH" in caplog.text
```

### Mocks Parciales

```python
def test_partial_mock(mock_session):
    # Mock solo get(), deja post() real
    mock_session.get.return_value = Mock(status_code=200, json=lambda: {"data": []})
    # mock_session.post no mockeado → fallará si se llama (detecta uso incorrecto)
```

---

## 📊 Métricas de Calidad

| Métrica | Target | Herramienta |
|---------|--------|-------------|
| Cobertura líneas | > 70% | `pytest --cov` |
| Cobertura branches | > 60% | `pytest --cov --cov-branch` |
| Tests unitarios | > 50 | `pytest --collect-only` |
| Tiempo total CI | < 3 min | GitHub Actions |
| Flakiness | 0% | Re-ejecutar 3x |

---

## 🚀 TDD Workflow (Recomendado)

```bash
# 1. Escribe test que FALLA
pytest tests/test_classifier.py::test_nuevo_caso -v
# FAILED

# 2. Implementa código mínimo para PASS
# Edita monitor.py / sources/

# 3. Corre test → PASS
pytest tests/test_classifier.py::test_nuevo_caso -v
# PASSED

# 4. Refactoriza (tests siguen pasando)
# 5. Corre suite completa
pytest tests/ -v

# 6. Commit
git add tests/ monitor.py
git commit -m "test: agregar caso nuevo_caso; feat: implementar soporte"
```

---

## 📚 Recursos

- [pytest docs](https://docs.pytest.org/)
- [pytest-mock](https://github.com/pytest-dev/pytest-mock) - `mocker` fixture
- [responses](https://github.com/getsentry/responses) - Mock HTTP a nivel `requests`
- [freezegun](https://github.com/spulec/freezegun) - Mock tiempo
- [hypothesis](https://hypothesis.readthedocs.io/) - Property-based testing