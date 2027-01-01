# Desarrollo Local

Guía para contribuir, debuggear, testear y extender el monitor en tu máquina.

---

## 🛠️ Setup del Entorno

### 1. Clona y crea venv

```bash
git clone https://github.com/ch0p11/TRABAJO-PRACTICA.git
cd TRABAJO-PRACTICA

# Python 3.10+
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Instala en modo editable + deps de desarrollo
pip install -e .[dev]

# Instala pre-commit hooks
pre-commit install
```

### 2. Configura variables

```bash
cp .env.example .env
# Edita .env con tu editor
# Mínimo para testing:
# TELEGRAM_BOT_TOKEN=123:fake
# TELEGRAM_CHAT_ID=123456789
```

### 3. Verifica instalación

```bash
# CLI disponible
monitor-empleabilidad --help

# Tests pasan
pytest tests/ -v

# Lint limpio
ruff check . && ruff format --check .

# Type check
mypy .
```

---

## 🏗️ Estructura del Proyecto

```
TRABAJO-PRACTICA/
├── monitor.py              # CLI principal, clasificador, Telegram, estado, orquestación
├── sources/                # Paquete de fuentes (modular)
│   ├── __init__.py         # Registro SOURCES, SOURCE_NAMES
│   ├── base.py             # Utilidades compartidas (HTTP, parsing, make_item)
│   ├── chilepaisminero.py  # Fuente 1
│   ├── portalminero.py     # Fuente 2
│   ├── ...                 # Una por fuente
│   └── bne.py              # Fuente 12
├── config.yaml             # Config centralizada (con interpolation ${VAR:-default})
├── requirements.txt        # Deps runtime
├── pyproject.toml          # Build, lint, type, test config
├── .pre-commit-config.yaml # Hooks pre-commit
├── tests/                  # Pytest suite
│   ├── test_classifier.py
│   ├── test_sources.py
│   ├── test_deduplication.py
│   ├── test_state.py
│   ├── test_config.py
│   └── conftest.py
├── docs/                   # MkDocs (GitHub Pages)
├── .github/
│   ├── workflows/          # CI, Monitor, Docs
│   └── ISSUE_TEMPLATE/     # Bug, Feature, New Source
├── Dockerfile
├── docker-compose.yml
├── CHANGELOG.md
├── CONTRIBUTING.md
├── SECURITY.md
├── CODE_OF_CONDUCT.md
└── LICENSE
```

---

## 🔄 Flujo de Desarrollo

### 1. Crear branch

```bash
git checkout main
git pull
git checkout -b feat/mi-nueva-feature
# o: fix/bug-descripcion, docs/readme-update, source/nueva-fuente
```

### 2. Desarrolla + Test local

```bash
# Cambia código
# Ejecuta dry-run frecuentemente
python monitor.py --dry-run --no-gemini

# Corre tests relacionados
pytest tests/test_classifier.py -v
pytest tests/test_sources.py::test_chiletrabajos_fetch -v
```

### 3. Pre-commit (auto en commit, o manual)

```bash
pre-commit run --all-files
# Equivale a:
# ruff check --fix .
# ruff format .
# mypy .
# basic checks (yaml, toml, json, merge-conflict, etc.)
```

### 4. Commit convencional

```bash
git add -A
git commit -m "feat: agregar fuente NuevaFuente con soporte JSON-LD"
# Tipos: feat, fix, docs, refactor, test, chore, perf, style
```

### 5. Push y PR

```bash
git push origin feat/mi-nueva-feature
# Abre PR en GitHub → usa plantilla PULL_REQUEST_TEMPLATE.md
```

---

## 🧪 Testing

### Estructura de tests

```bash
tests/
├── conftest.py              # Fixtures compartidos (mock_session, sample_html, etc.)
├── test_classifier.py       # deterministic_decision() - casos positivos/negativos
├── test_sources.py          # fetch_*() con responses mock
├── test_deduplication.py    # canonical_url, alert_fingerprint_keys
├── test_state.py            # load_state, save_state, migración v1→v2
├── test_config.py           # Carga config.yaml + env vars
└── test_integration.py      # Tests de integración (opcional, lentos)
```

### Ejecutar tests

```bash
# Todos
pytest tests/ -v

# Solo rápidos (unitarios)
pytest tests/ -v -m "not slow"

# Con cobertura
pytest tests/ --cov=. --cov-report=term-missing --cov-report=html

# Un test específico
pytest tests/test_classifier.py::test_junior_mining_job -v

# Con output en vivo
pytest tests/ -v -s
```

### Fixtures útiles (`conftest.py`)

```python
# tests/conftest.py
import pytest
from unittest.mock import Mock
import requests

@pytest.fixture
def mock_session():
    """requests.Session mockeado para tests de fuentes."""
    return Mock(spec=requests.Session)

@pytest.fixture
def sample_jobposting_ld():
    """JSON-LD JobPosting típico."""
    return {
        "@context": "https://schema.org",
        "@type": "JobPosting",
        "title": "Ingeniero Junior Mina",
        "description": "Se busca ingeniero civil de minas...",
        "hiringOrganization": {"@type": "Organization", "name": "Codelco"},
        "jobLocation": {"@type": "Place", "address": {"addressLocality": "Calama", "addressRegion": "Antofagasta", "addressCountry": "CL"}},
        "datePosted": "2027-01-15",
    }
```

### Mockear HTTP en tests de fuentes

```python
# tests/test_sources.py
import json
from sources.chiletrabajos import fetch_chiletrabajos

def test_chiletrabajos_fetch(mock_session, sample_jobposting_ld):
    # Mock de la página de listado
    list_html = '<div class="job-item"><h2 class="title"><a href="/trabajo/12345">Ingeniero Junior Mina</a></h2>...</div>'
    mock_session.get.return_value.text = list_html
    mock_session.get.return_value.status_code = 200
    
    # Mock del detalle JSON-LD
    detail_html = f'<script type="application/ld+json">{json.dumps(sample_jobposting_ld)}</script>'
    # Segunda llamada a get() = detalle
    mock_session.get.side_effect = [
        Mock(text=list_html, status_code=200),
        Mock(text=detail_html, status_code=200),
    ]
    
    items = fetch_chiletrabajos(mock_session, set(), {"enrich": True, "chiletrabajos_max_details": 1})
    
    assert len(items) == 1
    assert items[0]["title"] == "Ingeniero Junior Mina"
    assert "ingeniero civil de minas" in items[0]["content"].lower()
```

---

## 🐛 Debugging

### Logs verbosos

```bash
# El monitor ya loggea con timestamps UTC
python monitor.py --dry-run 2>&1 | head -50
```

### Debug una fuente específica

```python
# debug_source.py
from sources import SOURCES, build_http_session
from monitor import load_state, DEFAULT_STATE_FILE

sess = build_http_session()
state, _ = load_state(DEFAULT_STATE_FILE)

# IDs ya vistos para esta fuente
known = {k.split(":", 1)[1] for k in state["seen"] if k.startswith("chiletrabajos:")}

source = next(s for s in SOURCES if s["id"] == "chiletrabajos")
config = {"enrich": True, "chiletrabajos_max_details": 2}

items = source["fetch"](sess, known, config)
print(f"Items nuevos: {len(items)}")
for it in items:
    print(f"  {it['id']}: {it['title'][:60]} @ {it['company']}")
    print(f"    Link: {it['link']}")
    print(f"    Content len: {len(it['content'])}")
```

```bash
python debug_source.py
```

### Inspeccionar estado

```bash
# Ver state/seen.json formateado
python -m json.tool state/seen.json | head -50

# Contar items por fuente
python -c "
import json
data = json.load(open('state/seen.json'))
from collections import Counter
c = Counter(k.split(':')[0] for k in data['seen'])
for src, cnt in c.most_common():
    print(f'{src}: {cnt}')
"
```

### Profiling

```bash
# CPU profile
python -m cProfile -o profile.stats monitor.py --dry-run --no-gemini
python -c "import pstats; p=pstats.Stats('profile.stats'); p.sort_stats('cumulative').print_stats(30)"

# Memory profile (requiere memory_profiler)
pip install memory_profiler
python -m memory_profiler monitor.py --dry-run --no-gemini
```

---

## 🔧 Extender el Monitor

### Agregar una nueva fuente

Ver [Guía completa](../contributing/new-source.md). Resumen:

1. Crea `sources/minuevafuente.py` con función `fetch(sess, known_ids, config)`
2. Registra en `sources/__init__.py`
3. Agrega config en `config.yaml`
4. Test en `tests/test_sources.py`
5. Documenta en `docs/config/sources.md` y `README.md`

### Modificar el clasificador

El clasificador determinista está en `monitor.py` → `deterministic_decision()`.

**Puntos clave:**
- Regex de entrada: `ENTRY_RE`, `ENTRY_PROGRAM_STRONG_RE`
- Regex de carrera minera: `MINING_CAREER_RE`, `CAREER_LIST_MINING_RE`
- Regex de contexto minero: `MINING_CONTEXT_RE`
- Exclusiones: `NON_MINING_CAREER_RE`, `NON_ENGINEERING_ROLE_RE`, `NON_MINING_STUDY_RE`
- Señales: `practice_signal`, `entry_signal`, `career`, `mining_context`

**Para testear cambios:**
```bash
# Dry-run muestra decisión de cada item
python monitor.py --dry-run --no-gemini 2>&1 | grep -E "(MATCH|no MATCH)"

# Test unitario
pytest tests/test_classifier.py -v
```

### Agregar notificador (Telegram → Discord/Email/Slack)

Ver `monitor.py` → `send_telegram_message()` y `format_alert()`.

**Arquitectura futura (config.yaml):**
```yaml
notifiers:
  - type: telegram
    chat_id: "${TELEGRAM_CHAT_ID}"
  - type: discord
    webhook_url: "${DISCORD_WEBHOOK}"
  - type: email
    smtp_host: "smtp.gmail.com"
    to: "user@gmail.com"
```

---

## 📦 Build y Publicación (Maintainers)

### Build local

```bash
pip install hatch
hatch build
# Crea dist/*.tar.gz y dist/*.whl
```

### Test instalación

```bash
pip install dist/monitor_empleabilidad_minera-1.2.0-py3-none-any.whl
monitor-empleabilidad --help
monitor-empleabilidad --dry-run --no-gemini
```

### Publicar a PyPI

```bash
# 1. Bump version en pyproject.toml y monitor.py docstring
# 2. Actualiza CHANGELOG.md
# 3. Tag
git tag v1.2.0
git push origin v1.2.0

# 4. GitHub Actions (release.yml) publica automáticamente
# O manual:
hatch publish
```

---

## 💡 Tips de Productividad

### VS Code / Cursor Settings

```json
// .vscode/settings.json
{
  "python.defaultInterpreterPath": "${workspaceFolder}/.venv/bin/python",
  "python.linting.enabled": true,
  "python.linting.ruffEnabled": true,
  "python.formatting.provider": "ruff",
  "editor.formatOnSave": true,
  "editor.codeActionsOnSave": {
    "source.fixAll.ruff": "explicit",
    "source.organizeImports.ruff": "explicit"
  },
  "python.testing.pytestEnabled": true,
  "python.testing.pytestArgs": ["tests"],
  "python.analysis.typeCheckingMode": "basic",
  "python.analysis.diagnosticMode": "workspace"
}
```

### Aliases útiles (`.bashrc` / `.zshrc`)

```bash
alias mem='python monitor.py --dry-run --no-gemini'
alias memt='python monitor.py --test'
alias memc='python monitor.py --chat-id'
alias memr='python monitor.py --reseed'
alias testf='pytest tests/ -v'
alias lint='ruff check . && ruff format --check . && mypy .'
```

### Git hooks manuales (sin pre-commit)

```bash
# Pre-push: corre tests rápidos
cat > .git/hooks/pre-push <<'EOF'
#!/bin/sh
echo "🧪 Running tests before push..."
pytest tests/ -x -q --tb=short || exit 1
echo "✅ Tests passed"
EOF
chmod +x .git/hooks/pre-push
```