# Variables de Entorno

Todas las variables se pueden definir en:
1. **GitHub Secrets** (para Actions) → Settings → Secrets and variables → Actions
2. **GitHub Variables** (para config no secreta) → Settings → Secrets and variables → Actions → Variables
3. **Archivo `.env` local** (para desarrollo/Docker) → `cp .env.example .env`
4. **Variables de entorno del sistema** (override total)

> **Prioridad:** Env vars del sistema > `.env` > GitHub Secrets/Variables > defaults en código

---

## 🔐 Obligatorias (para alertas)

| Variable | Descripción | Ejemplo |
|----------|-------------|---------|
| `TELEGRAM_BOT_TOKEN` | Token del bot creado en [@BotFather](https://t.me/BotFather) | `123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ` |
| `TELEGRAM_CHAT_ID` | ID del chat destino (usuario o grupo). Se detecta auto si falta. | `123456789` o `-1001234567890` |

---

## 🤖 Opcionales: Gemini AI

| Variable | Default | Descripción |
|----------|---------|-------------|
| `GEMINI_API_KEY` | - | API Key de [Google AI Studio](https://aistudio.google.com/). Mejora clasificación y genera resúmenes. |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Modelo a usar. Opciones: `gemini-2.5-flash`, `gemini-2.5-pro`, `gemini-1.5-flash`, `gemini-1.5-pro` |

> **Sin `GEMINI_API_KEY`** el monitor usa solo reglas deterministas (más estrictas, cero falsos positivos por IA).

---

## ⚙️ Configuración de Fuentes (GitHub Variables recomendado)

Estas variables controlan cuántas páginas y detalles consulta cada fuente. **Máximo por corrida** para no saturar APIs ni exceder timeouts de GitHub Actions (10 min).

| Variable | Default | Fuente | Qué controla |
|----------|---------|--------|--------------|
| `COMPUTRABAJO_MAX_DETAILS` | `8` | Computrabajo | Detalles JSON-LD a consultar (candidatos con pinta minera) |
| `LINKEDIN_MAX_DETAILS` | `8` | LinkedIn | Detalles HTML a consultar (rate limit estricto: ~30 req/min) |
| `TRABAJANDO_MAX_DETAILS` | `8` | Trabajando.com | Detalles API a consultar |
| `TRABAJAENMINERIA_MAX_DETAILS` | `8` | TrabajaEnMineria | Detalles JSON-LD a consultar |
| `CHILETRABAJOS_MAX_DETAILS` | `8` | Chiletrabajos | Detalles JSON-LD a consultar |
| `FIRSTJOB_MAX_DETAILS` | `12` | FirstJob | Detalles HTML a consultar |
| `CHILETRABAJOS_PAGES` | `2` | Chiletrabajos | Páginas de listado a recorrer por query |
| `FIRSTJOB_PAGES` | `2` | FirstJob | Páginas de listado a recorrer por query |
| `BNE_PAGES` | `2` | BNE | Páginas de listado a recorrer por query |

> **Tip:** En GitHub usa **Variables** (no Secrets) para estas, así se ven en la UI y son fáciles de cambiar sin re-deploy.

---

## 🌐 Chile País Minero (WordPress)

| Variable | Default | Descripción |
|----------|---------|-------------|
| `WP_BASE_URL` | `https://chilepaisminero.com` | Base URL del WordPress |
| `CATEGORY_SLUG` | `trabajo-y-capacitacion` | Slug de la categoría de ofertas |
| `CMP_CATEGORY_ID` | `100` | Fallback ID si no encuentra la categoría por slug |

---

## 📊 Comportamiento del Monitor

| Variable | Default | Descripción |
|----------|---------|-------------|
| `FIRST_RUN_ALERT_DAYS` | `7` | Días hacia atrás para alertar en la **primera corrida** (luego solo items nuevos). `0` = alertar todo histórico. |
| `STATE_FILE` | `state/seen.json` | Ruta del archivo de estado. Útil para testing: `STATE_FILE=/tmp/test_seen.json` |

---

## 🐳 Docker / Despliegue

| Variable | Default | Descripción |
|----------|---------|-------------|
| `TZ` | `America/Santiago` | Timezone para logs y fechas mostradas |
| `PYTHONIOENCODING` | `utf-8` | Encoding forzado (importante en Windows) |

---

## 📋 Ejemplo completo `.env`

```bash
# === OBLIGATORIAS ===
TELEGRAM_BOT_TOKEN=123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ
TELEGRAM_CHAT_ID=123456789

# === OPCIONAL: GEMINI ===
GEMINI_API_KEY=AIzaSyC...
GEMINI_MODEL=gemini-2.5-flash

# === LÍMITES POR FUENTE (ajusta según necesites) ===
COMPUTRABAJO_MAX_DETAILS=8
LINKEDIN_MAX_DETAILS=8
TRABAJANDO_MAX_DETAILS=8
TRABAJAENMINERIA_MAX_DETAILS=8
CHILETRABAJOS_MAX_DETAILS=8
FIRSTJOB_MAX_DETAILS=12
CHILETRABAJOS_PAGES=2
FIRSTJOB_PAGES=2
BNE_PAGES=2

# === CHILE PAÍS MINERO ===
WP_BASE_URL=https://chilepaisminero.com
CATEGORY_SLUG=trabajo-y-capacitacion
CMP_CATEGORY_ID=100

# === COMPORTAMIENTO ===
FIRST_RUN_ALERT_DAYS=7
STATE_FILE=state/seen.json

# === DOCKER ===
TZ=America/Santiago
PYTHONIOENCODING=utf-8
```

---

## 🔄 GitHub Actions: Secrets vs Variables

| Tipo | Para qué | Visibilidad |
|------|----------|-------------|
| **Secrets** | Tokens, passwords, keys | Ocultos en logs, solo en runtime |
| **Variables** | Config, límites, flags | Visibles en UI, logs, fáciles de cambiar |

**Recomendación:**
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `GEMINI_API_KEY` → **Secrets**
- `GEMINI_MODEL`, `*_MAX_DETAILS`, `*_PAGES`, `FIRST_RUN_ALERT_DAYS` → **Variables**

---

## 🧪 Testing local con variables temporales

```bash
# PowerShell
$env:TELEGRAM_BOT_TOKEN="123:abc"; $env:TELEGRAM_CHAT_ID="123"; python monitor.py --dry-run

# Bash
TELEGRAM_BOT_TOKEN="123:abc" TELEGRAM_CHAT_ID="123" python monitor.py --dry-run

# Con STATE_FILE temporal (no toca tu estado real)
STATE_FILE=/tmp/test_seen.json python monitor.py --dry-run --no-gemini
```