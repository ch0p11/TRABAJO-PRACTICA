# Agregar una Nueva Fuente

Las **nuevas fuentes son la contribución de mayor impacto**. Este documento guía el proceso completo: desde el análisis del sitio hasta el PR listo para merge.

---

## 📋 Checklist Rápido

- [ ] El sitio es **público** (no requiere login)
- [ ] Tiene ofertas relevantes para **ingeniería de minas nivel entrada** en Chile
- [ ] **No duplica** una fuente existente (ver lista en README)
- [ ] Responde en **< 10s** (para no hacer timeout en GitHub Actions)
- [ ] Permite **filtrar por fecha/keywords** (para no traer todo el histórico)

---

## 🔍 Paso 1: Análisis del Sitio

### ¿Qué buscar?

| Aspecto | Qué verificar | Herramientas |
|---------|---------------|--------------|
| **Tipo** | API REST/JSON, GraphQL, HTML SSR, RSS, WordPress REST | DevTools Network tab |
| **Autenticación** | ¿Headers? ¿Tokens en página? ¿Cookies? | DevTools → Headers, Application |
| **Paginación** | Offset/limit, cursor, page/size, scroll infinito | Network tab |
| **Filtros** | Keywords, ubicación, categoría, fecha, experiencia | UI + Network params |
| **Detalle** | ¿URL única por oferta? ¿JSON-LD? ¿API detalle? | Click oferta → Network |
| **Rate limit** | ¿429? ¿Headers `Retry-After`? ¿Límite visible? | Múltiples requests |
| **Robots.txt** | ¿Permite scraping? | `/robots.txt` |

### Plantilla de Análisis

```markdown
## Nueva Fuente: [Nombre]

- **URL base:** https://ejemplo.cl/ofertas
- **Tipo:** HTML SSR / API JSON / WordPress REST / GraphQL
- **Autenticación:** Ninguna / Header `x-api-key` / Token en página / Cookies
- **Paginación:** `?page=1&size=20` (offset/limit)
- **Filtros disponibles:**
  - `q` / `keywords`: texto libre
  - `location`: "Chile", "Región de Antofagasta"
  - `category`: "Minería", "Ingeniería"
  - `experience`: "sin_experiencia", "0-1"
  - `date_from`: "2027-01-01"
- **Detalle:** URL `/oferta/{id}` + JSON-LD JobPosting en HTML
- **Rate limit:** ~30 req/min (observado 429 a 50 req/min)
- **Robots.txt:** Permite `/ofertas*` y `/oferta/*`
- **Campos relevantes:** id, title, company, location, description, date, url, experience_level
- **Ejemplo respuesta:** (pega JSON/HTML muestra)
```

---

## 🛠️ Paso 2: Implementación

### Estructura de Archivo

```python
# sources/minuevafuente.py
"""Fuente: Mi Nueva Fuente

Descripción breve: qué trae, qué tipo de ofertas, particularidades.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Set

import requests
from bs4 import BeautifulSoup

from .base import (
    SourceError,
    build_http_session,
    make_item,
    clean_html,
    fold,
    _parse_datetime_flexible,
    _fields_from_iso,
    _now_fields,
    _is_foreign_location,
)

SOURCE_ID = "minuevafuente"
SOURCE_NAME = "Mi Nueva Fuente"

# Regex/constantes específicas de esta fuente
_ENTRY_KEYWORDS = ["trainee", "aprendiz", "junior", "sin experiencia", "graduado"]
_MAX_PAGES = 3
_PER_PAGE = 20


def fetch(sess: requests.Session, known_ids: Set[str], config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Función principal que el monitor llama.
    
    Args:
        sess: requests.Session con retry/backoff configurado
        known_ids: Set de IDs ya vistos (para no reprocesar)
        config: Dict con config.yaml + env vars (ej: max_details, pages)
    
    Returns:
        Lista de dicts normalizados con make_item()
    
    Raises:
        SourceError: Si la fuente falla (red, HTTP >=400, formato inesperado)
    """
    items: List[Dict[str, Any]] = []
    
    # 1. Configuración desde config.yaml / env vars
    max_pages = config.get("minuevafuente_pages", _MAX_PAGES)
    max_details = config.get("minuevafuente_max_details", 8)
    enrich = config.get("enrich", True)
    
    # 2. Paginación
    for page in range(1, max_pages + 1):
        url = f"https://ejemplo.cl/api/ofertas"
        params = {
            "page": page,
            "size": _PER_PAGE,
            "keywords": "trainee,aprendiz,junior",  # O una request por keyword
            "location": "Chile",
        }
        
        try:
            resp = sess.get(url, params=params, timeout=25)
        except requests.RequestException as exc:
            raise SourceError(f"Error de red en {url}: {exc}") from exc
        
        if resp.status_code >= 400:
            raise SourceError(f"HTTP {resp.status_code} en {url}: {clean_html(resp.text)[:160]}")
        
        try:
            data = resp.json()
        except ValueError as exc:
            raise SourceError(f"Respuesta no JSON en {url}") from exc
        
        ofertas = data.get("data") or data.get("ofertas") or []
        if not ofertas:
            break  # No más resultados
        
        new_in_page = 0
        for raw in ofertas:
            if not isinstance(raw, dict):
                continue
            
            item_id = str(raw.get("id") or "").strip()
            if not item_id or item_id in known_ids:
                continue
            
            # 3. Filtros básicos (ubicación, etc.)
            location = raw.get("ubicacion") or raw.get("location") or ""
            if _is_foreign_location(location):
                continue
            
            # 4. Normalización con make_item()
            title = clean_html(raw.get("titulo") or raw.get("title") or "")
            if not title:
                continue
            
            company = clean_html(raw.get("empresa") or raw.get("company") or "")
            
            # Fecha
            date_raw = raw.get("fecha_publicacion") or raw.get("date")
            if date_raw:
                date_local, date_gmt = _fields_from_iso(date_raw)
            else:
                date_local, date_gmt = _now_fields()
            
            # Descripción
            description = clean_html(raw.get("descripcion") or raw.get("description") or "")
            
            # Link
            link = raw.get("url") or f"https://ejemplo.cl/oferta/{item_id}"
            
            item = make_item(
                source_id=SOURCE_ID,
                source_name=SOURCE_NAME,
                item_id=item_id,
                title=title,
                link=link,
                date_local=date_local,
                date_gmt=date_gmt,
                company=company,
                location=location,
                excerpt=description[:500],
                content=description,
                is_listing=True,
            )
            items.append(item)
            new_in_page += 1
        
        # Página completa conocida → no seguir paginando
        if new_in_page == 0:
            break
    
    if not items:
        # No es error, solo no hay novedades
        return items
    
    # 5. Enriquecimiento (detalle JSON-LD / API) para candidatos
    if enrich and max_details > 0:
        candidates = [it for it in items if _candidate_for_detail(it["title"])]
        candidates.sort(key=lambda it: 0 if _mining_hint(it["title"], it.get("company", "")) else 1)
        
        for it in candidates[:max_details]:
            detail = _fetch_detail(sess, it["link"])
            if detail:
                # Reconstruir item con datos enriquecidos
                it.update(detail)
                # Recalcular text field
                it["text"] = " ".join(filter(None, [
                    it["title"], it.get("company", ""), it.get("location", ""), it["content"]
                ]))
    
    return items


# --- Helpers privados ---

def _candidate_for_detail(title: str) -> bool:
    """¿Vale la pena consultar el detalle de este aviso?"""
    ft = fold(title)
    # Debe tener señal de entrada
    if not any(kw in ft for kw in _ENTRY_KEYWORDS):
        return False
    # No debe ser obviamente ajeno
    if re.search(r"operador|mantenedor|tecnico|chofer|guardia", ft):
        return False
    return True


def _mining_hint(title: str, company: str) -> bool:
    """¿Tiene pinta de ser minero? (para priorizar detalles)"""
    mining_terms = [
        "miner", "minas", "codelco", "bhp", "antofagasta", "collahuasi",
        "escondida", "pelambres", "teck", "kinross", "anglo", "glencore",
    ]
    text = fold(f"{title} {company}")
    return any(t in text for t in mining_terms)


def _fetch_detail(sess: requests.Session, link: str) -> Dict[str, Any] | None:
    """Consulta detalle (JSON-LD / API) y devuelve dict con campos a actualizar."""
    try:
        resp = sess.get(link, timeout=20)
    except Exception:
        return None
    
    if resp.status_code >= 400:
        return None
    
    # JSON-LD
    soup = BeautifulSoup(resp.text, "html.parser")
    for sc in soup.find_all("script", type="application/ld+json"):
        try:
            import json
            data = json.loads(sc.string or "")
        except Exception:
            continue
        if isinstance(data, dict) and data.get("@type") == "JobPosting":
            return _parse_jobposting(data)
        if isinstance(data, list):
            for obj in data:
                if isinstance(obj, dict) and obj.get("@type") == "JobPosting":
                    return _parse_jobposting(obj)
    
    # Fallback HTML
    # ... selectores específicos del sitio
    return None


def _parse_jobposting(obj: Dict[str, Any]) -> Dict[str, Any]:
    """Extrae campos estándar de JSON-LD JobPosting."""
    from .base import clean_html
    out = {}
    out["title"] = clean_html(obj.get("title"))
    out["content"] = clean_html(obj.get("description"))
    org = obj.get("hiringOrganization")
    if isinstance(org, dict):
        out["company"] = clean_html(org.get("name"))
    loc = obj.get("jobLocation")
    if isinstance(loc, dict):
        addr = loc.get("address")
        if isinstance(addr, dict):
            parts = [clean_html(addr.get(k)) for k in ("addressLocality", "addressRegion", "addressCountry")]
            out["location"] = ", ".join(p for p in parts if p)
    date_posted = obj.get("datePosted")
    if date_posted:
        out["date_posted"] = str(date_posted)[:10]
    return out
```

### Registro en `sources/__init__.py`

```python
# sources/__init__.py
# ... imports existentes ...

from .minuevafuente import fetch as fetch_minuevafuente, SOURCE_ID, SOURCE_NAME

# Agregar al final de SOURCES (orden = prioridad deduplicación)
SOURCES.append({
    "id": SOURCE_ID,
    "name": SOURCE_NAME,
    "fetch": fetch_minuevafuente,
    "retry_403": False,  # True si la fuente devuelve 403 transitorios
})
```

---

## ⚙️ Paso 3: Configuración

### En `config.yaml`

```yaml
sources:
  minuevafuente:
    max_details: ${MINUEVAFUENTE_MAX_DETAILS:-8}
    pages: ${MINUEVAFUENTE_PAGES:-3}
    # Parámetros específicos si los hay
    api_base: "https://ejemplo.cl/api"
    keywords: "trainee,aprendiz,junior,sin experiencia,graduado"
```

### En `.env.example` (si necesita secrets)

```bash
# Mi Nueva Fuente
MINUEVAFUENTE_API_KEY=  # Si requiere API key
MINUEVAFUENTE_MAX_DETAILS=8
MINUEVAFUENTE_PAGES=3
```

---

## 🧪 Paso 4: Tests

### Test Unitario (`tests/test_sources.py`)

```python
import pytest
from unittest.mock import Mock
import requests
import json

from sources.minuevafuente import fetch, _candidate_for_detail, _mining_hint


def test_candidate_for_detail():
    assert _candidate_for_detail("Ingeniero Junior Mina") is True
    assert _candidate_for_detail("Trainee Ingeniería Minas") is True
    assert _candidate_for_detail("Operador Cargador") is False  # Excluido
    assert _candidate_for_detail("Gerente Senior") is False   # Sin señal entrada


def test_mining_hint():
    assert _mining_hint("Ingeniero Junior", "Codelco") is True
    assert _mining_hint("Trainee", "BHP") is True
    assert _mining_hint("Junior", "Consultora Genérica") is False


def test_fetch_mocked(mock_session):
    # Mock de respuesta API
    api_response = {
        "data": [
            {
                "id": "123",
                "titulo": "Ingeniero Junior Mina",
                "empresa": "Codelco",
                "ubicacion": "Calama, Antofagasta",
                "descripcion": "Se busca ingeniero civil de minas...",
                "fecha_publicacion": "2027-01-15T10:00:00Z",
                "url": "https://ejemplo.cl/oferta/123",
            }
        ]
    }
    mock_session.get.return_value = Mock(
        status_code=200,
        json=lambda: api_response,
        text=json.dumps(api_response)
    )
    
    items = fetch(mock_session, set(), {"enrich": False, "minuevafuente_pages": 1})
    
    assert len(items) == 1
    item = items[0]
    assert item["source_id"] == "minuevafuente"
    assert item["title"] == "Ingeniero Junior Mina"
    assert item["company"] == "Codelco"
    assert "ingeniero civil de minas" in item["content"].lower()
    assert item["link"] == "https://ejemplo.cl/oferta/123"


def test_fetch_empty(mock_session):
    mock_session.get.return_value = Mock(status_code=200, json=lambda: {"data": []})
    items = fetch(mock_session, set(), {"enrich": False})
    assert items == []


def test_fetch_http_error(mock_session):
    mock_session.get.return_value = Mock(status_code=500, text="Internal Server Error")
    with pytest.raises(SourceError, match="HTTP 500"):
        fetch(mock_session, set(), {"enrich": False})


def test_fetch_network_error(mock_session):
    import requests
    mock_session.get.side_effect = requests.RequestException("DNS failed")
    with pytest.raises(SourceError, match="error de red"):
        fetch(mock_session, set(), {"enrich": False})
```

### Fixture compartido (`tests/conftest.py`)

```python
# tests/conftest.py
import pytest
from unittest.mock import Mock
import requests

@pytest.fixture
def mock_session():
    return Mock(spec=requests.Session)
```

---

## 📝 Paso 5: Documentación

### En `docs/config/sources.md`

Agrega entrada en la tabla y sección detallada:

```markdown
## 13. Mi Nueva Fuente

- **URL:** https://ejemplo.cl/ofertas
- **Tipo:** API REST JSON
- **Qué trae:** Ofertas de ingeniería/minería con filtro "sin experiencia"
- **Config:**
  ```yaml
  minuevafuente:
    max_details: 8
    pages: 3
  ```
- **Rate limit:** ~30 req/min
- **Detalle:** JSON-LD en página de oferta
```

### En `README.md` (tabla "Fuentes revisadas")

```markdown
| Mi Nueva Fuente | API REST JSON | Ofertas de ingeniería/minería con filtro "sin experiencia" |
```

---

## 🚀 Paso 6: PR

### Título

```
feat(source): agregar fuente Mi Nueva Fuente (API REST, 8 detalles, 3 páginas)
```

### Body (usa plantilla PR)

```markdown
## Descripción
Agrega fuente Mi Nueva Fuente que provee ofertas de ingeniería/minería nivel entrada en Chile.

## Tipo de cambio
- [x] 🔌 Nueva fuente de empleo

## Testing
- [x] Tests unitarios en `tests/test_sources.py::test_fetch_mocked`
- [x] Dry-run local: `python monitor.py --dry-run --no-gemini` → 3 items nuevos
- [x] GitHub Actions CI pasa

## Checklist
- [x] `config.yaml` actualizado con límites
- [x] `.env.example` actualizado (si aplica)
- [x] `docs/config/sources.md` documentado
- [x] `README.md` tabla actualizada
- [x] `CHANGELOG.md` entrada en [Unreleased]
```

---

## 💡 Mejores Prácticas

| Práctica | Por qué |
|----------|---------|
| **Fail fast**: Lanza `SourceError` en HTTP >=400 o JSON inválido | El monitor aísla fallos y continúa con otras fuentes |
| **Respeta `known_ids`**: No devuelvas items ya vistos | Evita reprocesar y alertas duplicadas |
| **Paginación inteligente**: Para si página completa conocida | Ahorra requests y tiempo |
| **Rate limiting**: `time.sleep()` entre requests de detalle | Evita 429 / bans |
| **Timeouts**: Usa `sess.get(..., timeout=25)` | Evita colgar el monitor |
| **Logging**: `log(f"Fuente {name}: {len(items)} items")` | Visibilidad en GitHub Actions |
| **Type hints**: `-> List[Dict[str, Any]]` | Mantenibilidad |
| **Tests con mocks**: No hagas requests reales en tests | CI rápido, determinista, sin dependencias externas |

---

## 🐛 Debugging en Desarrollo

```bash
# Test rápido de tu fuente sola
python -c "
from sources import build_http_session
from sources.minuevafuente import fetch
sess = build_http_session()
items = fetch(sess, set(), {'enrich': True, 'minuevafuente_max_details': 2})
print(f'Items: {len(items)}')
for it in items:
    print(f'  {it[\"title\"]} @ {it[\"company\"]}')
"

# Ver logs detallados
python monitor.py --dry-run --no-gemini 2>&1 | grep -i "minuevafuente"
```

---

## 📚 Referencias

- [Código de fuentes existentes](https://github.com/ch0p11/TRABAJO-PRACTICA/tree/main/sources) - Ejemplos reales
- [Base utilities](https://github.com/ch0p11/TRABAJO-PRACTICA/blob/main/sources/base.py) - `make_item`, `build_http_session`, `_is_foreign_location`, etc.
- [JSON-LD JobPosting](https://schema.org/JobPosting) - Estándar para detalle
- [GitHub Actions timeout](https://docs.github.com/en/actions/using-workflows/workflow-syntax-for-github-actions#jobsjob_idtimeout-minutes) - 10 min por job