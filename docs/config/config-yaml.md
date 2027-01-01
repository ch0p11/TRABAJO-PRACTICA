# Archivo config.yaml

El archivo `config.yaml` centraliza toda la configuración del monitor de forma legible y versionable. Las variables de entorno tienen **prioridad** sobre este archivo (override).

## 📁 Ubicación

- **Por defecto:** `config.yaml` en la raíz del repo (versionado)
- **Override local:** `config.local.yaml` (ignorado por `.gitignore`, para secrets/local tweaks)

```bash
# Crea tu override local
cp config.yaml config.local.yaml
# Edita config.local.yaml con tus valores
```

---

## 🏗️ Estructura completa

```yaml
# === TELEGRAM ===
telegram:
  bot_token: "${TELEGRAM_BOT_TOKEN}"
  chat_id: "${TELEGRAM_CHAT_ID}"

# === GEMINI AI ===
gemini:
  api_key: "${GEMINI_API_KEY}"
  model: "${GEMINI_MODEL:-gemini-2.5-flash}"
  enabled: true

# === FUENTES: LÍMITES ===
sources:
  chiletrabajos:
    max_details: ${CHILETRABAJOS_MAX_DETAILS:-8}
    pages: ${CHILETRABAJOS_PAGES:-2}
  
  computrabajo:
    max_details: ${COMPUTRABAJO_MAX_DETAILS:-8}
  
  laborum:
    max_details: 0
  
  trabajando:
    max_details: ${TRABAJANDO_MAX_DETAILS:-8}
  
  linkedin:
    max_details: ${LINKEDIN_MAX_DETAILS:-8}
  
  firstjob:
    max_details: ${FIRSTJOB_MAX_DETAILS:-12}
    pages: ${FIRSTJOB_PAGES:-2}
  
  bne:
    pages: ${BNE_PAGES:-2}
  
  chilepaisminero:
    base_url: "${WP_BASE_URL:-https://chilepaisminero.com}"
    category_slug: "${CATEGORY_SLUG:-trabajo-y-capacitacion}"
    category_id: ${CMP_CATEGORY_ID:-100}
    max_pages: 4
    per_page: 50
  
  portalminero:
    page_url: "https://www.portalminero.com/ofertas-laborales"
    api_base: "https://rrhh.portalminero.com/api/v1"
  
  trabajaenmineria:
    url: "https://trabajaenmineria.cl/data/jobs.json"
    max_details: ${TRABAJAENMINERIA_MAX_DETAILS:-8}
  
  contutalento:
    base_url: "https://contutalento.cl"
    rest_base: "laboral"
    per_page: 50
    max_pages: 3
  
  conectaceim:
    base_url: "https://conecta.ceim.cl"
    rest_base: "job-listings"
    per_page: 50
    max_pages: 3

# === FILTROS DE CLASIFICACIÓN ===
filters:
  keywords_include:
    - "aprendiz"
    - "trainee"
    - "junior"
    - "graduado"
    # ... (ver config.yaml completo)
  
  keywords_exclude:
    - "operador"
    - "mantenedor"
    # ... (ver config.yaml completo)
  
  target_careers:
    - "ingeniería civil en minas"
    - "ingeniería de minas"
    # ... (ver config.yaml completo)
  
  experience_max_years: 0

# === ESTADO Y DEDUPLICACIÓN ===
state:
  file: "state/seen.json"
  first_run_alert_days: ${FIRST_RUN_ALERT_DAYS:-7}
  keep_seen: 15000
  keep_alert_fingerprints: 8000

# === NOTIFICADORES (FUTURO) ===
# notifiers:
#   - type: telegram
#     chat_id: "${TELEGRAM_CHAT_ID}"
#   - type: discord
#     webhook_url: "${DISCORD_WEBHOOK_URL}"

# === LOGGING ===
logging:
  level: "INFO"
  format: "[{timestamp}] {level}: {message}"
  timestamp_format: "%Y-%m-%d %H:%M:%SZ"
```

---

## 🔧 Interpolación de variables

El loader soporta `${VAR:-default}` (sintaxis bash):

```yaml
# Si GEMINI_MODEL no está definida, usa gemini-2.5-flash
model: "${GEMINI_MODEL:-gemini-2.5-flash}"

# Si CHILETRABAJOS_MAX_DETAILS no está definida, usa 8
max_details: ${CHILETRABAJOS_MAX_DETAILS:-8}
```

**Orden de resolución:**
1. Variable de entorno del sistema
2. Archivo `.env` (cargado por `monitor.py` al inicio)
3. Default en el YAML (`:-valor`)
4. Default hardcodeado en código

---

## 🎯 Personalización común

### Cambiar límites de una fuente

```yaml
# config.local.yaml
sources:
  linkedin:
    max_details: 4  # Reducir para evitar rate limit 429
  chiletrabajos:
    pages: 3        # Más páginas = más resultados, más tiempo
```

### Agregar palabras clave exclusivas

```yaml
# config.local.yaml
filters:
  keywords_exclude:
    - "operador"
    - "mantenedor"
    - "mi_palabra_excluir"  # Tu filtro personal
```

### Cambiar timezone de logs

```yaml
# config.local.yaml
logging:
  timestamp_format: "%Y-%m-%d %H:%M:%S %Z"
  # Requiere TZ=America/Santiago en env para %Z
```

---

## 🔒 Seguridad

| Archivo | Git | Uso |
|---------|-----|-----|
| `config.yaml` | ✅ Versionado | Config por defecto, docs, límites seguros |
| `config.local.yaml` | ❌ `.gitignore` | **Tus secrets, overrides locales** |
| `.env` | ❌ `.gitignore` | Secrets en desarrollo/Docker |

> **Nunca** pongas `TELEGRAM_BOT_TOKEN` o `GEMINI_API_KEY` en `config.yaml` versionado. Usa `${TELEGRAM_BOT_TOKEN}` y define el valor en `.env` / GitHub Secrets.

---

## 📝 Validación

El monitor valida la config al inicio. Errores comunes:

```bash
# YAML inválido
yaml.scanner.ScannerError: mapping values are not allowed here
  → Revisa indentación (2 espacios, no tabs)

# Variable no resuelta (solo warning)
WARNING: Variable TELEGRAM_BOT_TOKEN no definida, usando string literal "${TELEGRAM_BOT_TOKEN}"
  → Define la variable en .env / GitHub Secrets
```

---

## 🔄 Migración desde variables de entorno puras

Si venías usando solo `.env` / GitHub Secrets:

1. **No hace falta cambiar nada** - las env vars siguen funcionando (prioridad mayor)
2. **Opcional:** Mueve config no secreta a `config.yaml` para versionarla
3. **Ejemplo:** `COMPUTRABAJO_MAX_DETAILS=8` → quita de Secrets, pon en `config.yaml` y en GitHub Variables

---

## 📚 Referencia completa

Ver [`config.yaml`](../config.yaml) en la raíz del repo para la versión actualizada con todos los comentarios.