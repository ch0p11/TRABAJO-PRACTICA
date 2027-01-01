# Fuentes Soportadas

El monitor consulta **12 fuentes públicas** de empleo en Chile. Cada fuente está aislada: si una falla, las demás siguen funcionando.

---

## 📊 Resumen

| # | Fuente | Tipo | Frecuencia | Detalles | Rate Limit |
|---|--------|------|------------|----------|------------|
| 1 | [Chile País Minero](#1-chile-país-minero) | WordPress REST | 3x/hora | No | Bajo |
| 2 | [Portal Minero](#2-portal-minero) | API + Token embebido | 3x/hora | No | Bajo |
| 3 | [TrabajaEnMineria](#3-trabajaenmineria) | JSON + JSON-LD | 3x/hora | Sí (8) | Bajo |
| 4 | [Chiletrabajos](#4-chiletrabajos) | HTML + JSON-LD | 3x/hora | Sí (8) | Medio |
| 5 | [Computrabajo](#5-computrabajo) | HTML + JSON-LD | 3x/hora | Sí (8) | Medio |
| 6 | [Laborum](#6-laborum) | API interna | 3x/hora | No | Bajo |
| 7 | [Trabajando.com](#7-trabajandocom) | Nuxt SSR + API | 3x/hora | Sí (8) | Medio |
| 8 | [LinkedIn](#8-linkedin) | HTML invitado | 3x/hora | Sí (8) | **Alto** (429) |
| 9 | [FirstJob](#9-firstjob) | HTML SSR | 3x/hora | Sí (12) | Medio |
| 10 | [BNE](#10-bolsa-nacional-de-empleo-bne) | API pública Estado | 3x/hora | No | Bajo |
| 11 | [ConTuTalento](#11-contutalento) | WordPress CPT | 3x/hora | No | Bajo |
| 12 | [Conecta CEIM](#12-conecta-ceim) | WordPress CPT | 3x/hora | No | Bajo |

> **Detalles (Sí/Nº):** Si la fuente consulta el detalle completo de ofertas candidatas (JSON-LD, API, HTML) para mejorar clasificación. El número es el máximo por corrida (`*_MAX_DETAILS`).

---

## 1. Chile País Minero

- **URL:** `https://chilepaisminero.com`
- **Tipo:** WordPress REST API (`/wp-json/wp/v2/posts`)
- **Categoría:** `trabajo-y-capacitacion` (configurable via `CATEGORY_SLUG`)
- **Qué trae:** Noticias, convocatorias, artículos de empleabilidad minera
- **Filtrado:** Solo alerta si detecta señales de entrada (trainee, aprendiz, junior) + contexto minero
- **Config:**
  ```yaml
  chilepaisminero:
    base_url: "https://chilepaisminero.com"
    category_slug: "trabajo-y-capacitacion"
    category_id: 100
    max_pages: 4
    per_page: 50
  ```
- **Rate limit:** Muy bajo (WordPress público)
- **Conocido:** A veces la categoría cambia de ID; el monitor la busca por slug automáticamente

---

## 2. Portal Minero

- **URL:** `https://www.portalminero.com/ofertas-laborales`
- **Tipo:** HTML → extrae `apiToken` + `baseUrl` → llama `GET /api/v1/ofertas`
- **Qué trae:** Ofertas laborales publicadas directamente en el portal
- **Filtrado:** Solo Chile, descarta ubicaciones extranjeras
- **Detalles extra:** Profesión, área, tipo contrato, modalidad, fecha límite
- **Config:**
  ```yaml
  portalminero:
    page_url: "https://www.portalminero.com/ofertas-laborales"
    api_base: "https://rrhh.portalminero.com/api/v1"
  ```
- **Rate limit:** Bajo
- **Conocido:** El token expira; el monitor lo extrae fresco cada corrida

---

## 3. TrabajaEnMineria

- **URL:** `https://trabajaenmineria.cl/data/jobs.json`
- **Tipo:** Agregador JSON estático + JSON-LD en páginas origen
- **Qué trae:** Avisos de Chiletrabajos, portales de empresas mineras (Finning, Codelco, etc.)
- **Origen:** Cada aviso tiene `source` (ej: "Chiletrabajos", "Finning")
- **Detalle:** Consulta JSON-LD `JobPosting` de la URL original para descripción completa
- **Config:**
  ```yaml
  trabajaenmineria:
    max_details: 8
  ```
- **Rate limit:** Bajo (JSON estático + pocos detalles)

---

## 4. Chiletrabajos

- **URL:** `https://www.chiletrabajos.cl/encuentra-un-empleo`
- **Tipo:** HTML scraping + JSON-LD en detalle
- **Queries:** `trainee`, `aprendiz`, `graduado`, `junior`
- **Paginación:** Offset-based (`/0`, `/30`, `/60`...)
- **Detalle:** JSON-LD `JobPosting` en página de oferta
- **Config:**
  ```yaml
  chiletrabajos:
    max_details: 8
    pages: 2
  ```
- **Rate limit:** Medio (respeta `robots.txt`, delays implícitos)

---

## 5. Computrabajo

- **URL:** `https://cl.computrabajo.com/`
- **Tipo:** HTML scraping (artículos `box_offer`) + JSON-LD en detalle
- **Slugs:** `trabajo-de-mineria`, `trabajo-de-ingeniero-civil-en-minas`, `trabajo-de-trainee`, `trabajo-de-aprendiz`, `trabajo-de-junior`, `trabajo-de-sin-experiencia`
- **Detalle:** JSON-LD `JobPosting` + fallback selectores HTML
- **Config:**
  ```yaml
  computrabajo:
    max_details: 8
  ```
- **Rate limit:** Medio (Cloudflare a veces desafía)

---

## 6. Laborum

- **URL:** `https://www.laborum.cl/api/avisos/searchV2`
- **Tipo:** API interna pública (POST JSON)
- **Headers:** `x-site-id: BMCL`, `x-pre-session-token: UUID`
- **Queries:** `trainee`, `aprendiz`, `junior`, `sin experiencia`, `graduados`, `primer empleo` × área `mineria-petroleo-y-gas` + búsquedas generales
- **Config:** Sin límites de detalle (la API ya trae descripción completa)
- **Rate limit:** Bajo

---

## 7. Trabajando.com

- **URL:** `https://www.trabajando.cl/trabajo-{landing}`
- **Tipo:** Nuxt SSR (`__NUXT_DATA__`) + API detalle (`/api/ofertas/{id}`)
- **Landings:** `mineria`, `sin-experiencia`
- **Detalle:** API JSON con descripción, requisitos, carreras, tipo cargo, jornada
- **Config:**
  ```yaml
  trabajando:
    max_details: 8
  ```
- **Rate limit:** Medio

---

## 8. LinkedIn

- **URL:** `https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search`
- **Tipo:** HTML público de invitados (no requiere login)
- **Queries:** 9 combinaciones: `trainee mineria`, `trainee ingenieria minas`, `aprendiz mineria`, `junior mineria`, `sin experiencia mineria`, `graduados mineria programa`, `ingeniero civil en minas junior`, `ingeniero de minas junior`, `primer empleo ingeniero minas`
- **Detalle:** HTML + JSON-LD en página de oferta (`/jobs/view/{id}`)
- **Rate limit:** **ALTO** - Límite estricto ~30 req/min → 429 frecuente
- **Config:**
  ```yaml
  linkedin:
    max_details: 8  # Reducir a 4 si ves muchos 429
  ```
- **Mitigación:** `time.sleep(1.5)` entre detalles, para en 429

---

## 9. FirstJob

- **URL:** `https://firstjob.me/ofertas`
- **Tipo:** HTML SSR (portal de primer empleo)
- **Queries:** `trainee`, `aprendiz`, `junior`, `graduado`, `primer empleo`
- **Paginación:** `?page=N`
- **Detalle:** HTML en `/oferta/{id}/` (extrae `main` content)
- **Config:**
  ```yaml
  firstjob:
    max_details: 12
    pages: 2
  ```
- **Rate limit:** Medio

---

## 10. Bolsa Nacional de Empleo (BNE)

- **URL:** `https://www.bne.cl/api/ofertas/busqueda`
- **Tipo:** API pública del Estado (POST JSON)
- **Headers:** `Referer`, `Origin` requeridos
- **Queries:** `trainee`, `aprendiz`, `junior`, `graduado`, `mineria`, `minas`
- **Paginación:** `page` + `size=25`
- **Config:**
  ```yaml
  bne:
    pages: 2
  ```
- **Rate limit:** Bajo (infraestructura estatal)

---

## 11. ConTuTalento

- **URL:** `https://contutalento.cl`
- **Tipo:** WordPress CPT `laboral` (`/wp-json/wp/v2/laboral`)
- **Qué trae:** Avisos de empleabilidad minera
- **Config:**
  ```yaml
  contutalento:
    base_url: "https://contutalento.cl"
    rest_base: "laboral"
    per_page: 50
    max_pages: 3
  ```
- **Rate limit:** Muy bajo

---

## 12. Conecta CEIM

- **URL:** `https://conecta.ceim.cl`
- **Tipo:** WordPress CPT `job-listings` (`/wp-json/wp/v2/job-listings`)
- **Qué trae:** Ofertas del Centro de Entrenamiento Industrial y Minero
- **Config:**
  ```yaml
  conectaceim:
    base_url: "https://conecta.ceim.cl"
    rest_base: "job-listings"
    per_page: 50
    max_pages: 3
  ```
- **Rate limit:** Muy bajo

---

## ⚙️ Configuración de límites

Todas las fuentes con `max_details` respetan estas variables (config.yaml / GitHub Variables / .env):

| Variable | Default | Fuentes afectadas |
|----------|---------|-------------------|
| `COMPUTRABAJO_MAX_DETAILS` | 8 | Computrabajo |
| `LINKEDIN_MAX_DETAILS` | 8 | LinkedIn |
| `TRABAJANDO_MAX_DETAILS` | 8 | Trabajando.com |
| `TRABAJAENMINERIA_MAX_DETAILS` | 8 | TrabajaEnMineria |
| `CHILETRABAJOS_MAX_DETAILS` | 8 | Chiletrabajos |
| `FIRSTJOB_MAX_DETAILS` | 12 | FirstJob |
| `CHILETRABAJOS_PAGES` | 2 | Chiletrabajos |
| `FIRSTJOB_PAGES` | 2 | FirstJob |
| `BNE_PAGES` | 2 | BNE |

> **Por qué límites:** GitHub Actions tiene timeout de 10 min. Consultar detalle de cada oferta toma 1-3s. Sin límites, 12 fuentes × 50 ofertas = timeout garantizado.

---

## 🔌 Agregar una nueva fuente

Ver [Guía: Nueva fuente](../contributing/new-source.md) - es el proceso estándar para contribuir fuentes.

---

## 🐛 Reportar fuente caída

Si una fuente deja de funcionar:

1. Ejecuta `--dry-run` y revisa logs: `ERROR fuente Nombre: ...`
2. Abre issue con plantilla **Bug Report** incluyendo:
   - Nombre de la fuente
   - Error completo
   - Última vez que funcionó
3. El monitor **aisla el fallo** y sigue con las otras 11 fuentes