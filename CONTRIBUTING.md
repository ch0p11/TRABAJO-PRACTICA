# Guía de Contribución

¡Gracias por tu interés en contribuir! Este proyecto busca ser una herramienta útil para ingenieros de minas en Chile que buscan su primer trabajo. Toda ayuda es bienvenida.

## 🚀 Cómo empezar

### 1. Configuración del entorno

```bash
# Clona el repo
git clone https://github.com/ch0p11/TRABAJO-PRACTICA.git
cd TRABAJO-PRACTICA

# Crea entorno virtual (recomendado)
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Instala dependencias de desarrollo
pip install -e .[dev]

# Instala pre-commit hooks
pre-commit install
```

### 2. Ejecuta las pruebas

```bash
# Tests rápidos
pytest tests/ -v

# Con cobertura
pytest tests/ --cov=. --cov-report=term-missing

# Linting
ruff check .
ruff format .

# Type checking
mypy .
```

## 📋 Tipos de contribuciones bienvenidas

### 🐛 Reportar bugs
- Usa la plantilla de **Bug Report** en Issues
- Incluye: versión Python, SO, comando ejecutado, log completo, captura si aplica

### ✨ Solicitar features
- Usa la plantilla de **Feature Request**
- Explica el caso de uso y por qué beneficia a la comunidad objetivo

### 🔧 Agregar una nueva fuente de empleo
**Esta es la contribución de mayor impacto.** Sigue estos pasos:

1. **Crea un archivo nuevo** en `sources/`:
   ```python
   # sources/minuevafuente.py
   """Fuente: Mi Nueva Fuente"""
   from __future__ import annotations
   import requests
   from typing import Any, Dict, List, Set
   from .base import SourceError, build_http_session, make_item, clean_html, fold
   
   SOURCE_ID = "minuevafuente"
   SOURCE_NAME = "Mi Nueva Fuente"
   
   def fetch(sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]) -> List[Dict[str, Any]]:
       # Tu implementación aquí
       # Debe devolver lista de dicts normalizados con make_item()
       pass
   ```

2. **Registra la fuente** en `sources/__init__.py`:
   ```python
   from .minuevafuente import fetch as fetch_minuevafuente, SOURCE_ID, SOURCE_NAME
   
   SOURCES.append({
       "id": SOURCE_ID,
       "name": SOURCE_NAME,
       "fetch": fetch_minuevafuente,
       "retry_403": False,
   })
   ```

3. **Agrega tests** en `tests/test_sources.py`:
   ```python
   def test_minuevafuente_fetch(mock_session):
       # Test con respuesta mockeada
       pass
   ```

4. **Actualiza documentacion**:
   - `README.md`: tabla "Fuentes revisadas"
   - `config.yaml`: sección `sources.minuevafuente` con límites
   - `CHANGELOG.md`: entrada en `[Unreleased]`

### 🧪 Mejorar el clasificador
- Los regex están en `monitor.py` (función `deterministic_decision`)
- Agrega casos de prueba en `tests/test_classifier.py`
- Ejecuta `--dry-run` para validar sin enviar alertas

### 📝 Documentación
- Correcciones en README, docstrings, comentarios
- Traducciones (español/inglés)
- Ejemplos de uso

### 🎨 Código
- Refactoring, type hints, performance
- Respeta el estilo: `ruff format` + `ruff check --fix`

## ✅ Checklist para Pull Requests

Antes de abrir PR, verifica:

- [ ] Tests pasan: `pytest tests/ -x`
- [ ] Lint limpio: `ruff check . && ruff format --check .`
- [ ] Types OK: `mypy .`
- [ ] Pre-commit pasa: `pre-commit run --all-files`
- [ ] `CHANGELOG.md` actualizado (sección `[Unreleased]`)
- [ ] Documentación actualizada si aplica (README, config.yaml, docstrings)
- [ ] Commits atómicos y mensajes claros (convencional: `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`)

## 🏷️ Convención de commits

Usamos [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: agregar fuente LinkedIn
fix: corrección en parser de fechas Chiletrabajos
docs: actualizar README con nuevas variables de entorno
refactor: separar sources.py en módulos por fuente
test: agregar tests para clasificador determinista
chore: actualizar dependencias
```

## 🧪 Testing

### Estructura de tests
```
tests/
├── test_classifier.py      # deterministic_decision()
├── test_sources.py         # fetch_* functions (mocked)
├── test_deduplication.py   # alert_fingerprint_keys, canonical_url
├── test_state.py           # load_state, save_state, migración v1→v2
├── test_config.py          # carga config.yaml + env vars
└── conftest.py             # fixtures compartidos
```

### Mockear HTTP en tests de fuentes
```python
# tests/conftest.py
import pytest
import requests
from unittest.mock import Mock

@pytest.fixture
def mock_session():
    sess = Mock(spec=requests.Session)
    return sess

@pytest.fixture
def sample_html_response():
    return "<html>...</html>"
```

## 📦 Publicación (solo maintainers)

```bash
# Bump version en pyproject.toml y monitor.py
# Actualizar CHANGELOG.md
git tag v1.2.0
git push origin v1.2.0
# GitHub Actions publica a PyPI automáticamente
```

## 🤝 Código de Conducta

Este proyecto sigue el [Contributor Covenant](CODE_OF_CONDUCT.md). Al participar, te comprometes a respetarlo.

## 📞 Contacto

- Issues: [GitHub Issues](https://github.com/ch0p11/TRABAJO-PRACTICA/issues)
- Discusiones: [GitHub Discussions](https://github.com/ch0p11/TRABAJO-PRACTICA/discussions)
- Autor: [@ch0p11](https://github.com/ch0p11)

---

**¡Gracias por ayudar a que más ingenieros de minas encuentren su primer trabajo!** 🧑‍🏭⛏️