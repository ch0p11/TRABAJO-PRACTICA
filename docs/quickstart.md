# Guía Rápida

Elige tu método de despliegue preferido:

## 🥇 Opción A: GitHub Actions (Recomendada)

**Gratis, sin servidor, se ejecuta automático 3x/hora.**

### 1. Forkea el repo

[![Fork](https://img.shields.io/badge/Fork-ch0p11/TRABAJO--PRACTICA-blue?logo=github)](https://github.com/ch0p11/TRABAJO-PRACTICA/fork)

### 2. Crea tu Bot de Telegram

1. Abre Telegram y busca **[@BotFather](https://t.me/BotFather)**
2. Envía `/newbot`
3. Pon nombre: `Mi Monitor Minero` (o el que quieras)
4. Pon username: `mi_monitor_minero_bot` (debe terminar en `_bot`)
5. **Copia el token** que te da: `123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ`

### 3. Obtén tu Chat ID

**Opción 3a: Rápida (recomendada)**
1. Busca **[@userinfobot](https://t.me/userinfobot)** en Telegram
2. Envía `/start`
3. Copia tu `Id` (ej: `123456789` o `-1001234567890` para grupos)

**Opción 3b: Con el script**
```bash
# En tu máquina local con Python instalado
git clone https://github.com/TU_USUARIO/TRABAJO-PRACTICA.git
cd TRABAJO-PRACTICA
pip install -r requirements.txt
cp .env.example .env
# Edita .env y pon TELEGRAM_BOT_TOKEN
python monitor.py --chat-id
# Te dice: "Esperando un mensaje para el bot..."
# Escribe /start a tu bot en Telegram
# Te muestra: TELEGRAM_CHAT_ID=123456789
```

### 4. Configura Secrets en GitHub

En tu fork: **Settings → Secrets and variables → Actions → New repository secret**

| Secret | Obligatorio | Valor |
|--------|-------------|-------|
| `TELEGRAM_BOT_TOKEN` | ✅ Sí | Token de @BotFather |
| `TELEGRAM_CHAT_ID` | ✅ Sí | Tu chat_id (ver paso 3) |
| `GEMINI_API_KEY` | ❌ No | API key de [Google AI Studio](https://aistudio.google.com/) |

### 5. Permisos del Workflow

**Settings → Actions → General → Workflow permissions** → Selecciona **Read and write permissions** → Save.

> **Por qué:** El workflow hace commit a `state/seen.json` para recordar lo ya visto.

### 6. ¡Prueba y activa!

1. Ve a **Actions → Monitor Empleabilidad**
2. Click **Run workflow**
3. Marca ✅ *Enviar mensaje de prueba a Telegram*
4. Click **Run workflow**
5. Deberías recibir un mensaje de prueba en Telegram ✅

### 7. Listo

El cron `11,31,51 * * * *` (UTC) revisa las fuentes 3 veces por hora automáticamente.

---

## 🐳 Opción B: Docker (VPS, Raspberry Pi, NAS, Synology, etc.)

**Control total, ejecuta 24/7 en tu hardware.**

### Requisitos
- Docker + Docker Compose instalados
- Puerto 80/443 no necesario (solo salida HTTPS)

### Pasos

```bash
# 1. Clona
git clone https://github.com/ch0p11/TRABAJO-PRACTICA.git
cd TRABAJO-PRACTICA

# 2. Configura
cp .env.example .env
# Edita .env con tu editor favorito:
# nano .env
# Pon TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID

# 3. Levanta
docker compose up -d

# 4. Verifica logs
docker compose logs -f

# 5. Prueba
docker compose run --rm monitor python monitor.py --test
```

### Comandos útiles

```bash
# Ver logs en vivo
docker compose logs -f

# Ejecutar dry-run (simulación)
docker compose run --rm monitor python monitor.py --dry-run

# Detectar chat_id
docker compose run --rm monitor python monitor.py --chat-id

# Re-seed (marcar todo como visto sin alertar)
docker compose run --rm monitor python monitor.py --reseed

# Parar
docker compose down

# Actualizar imagen
docker compose pull && docker compose up -d
```

### Systemd (para auto-inicio en Linux)

```ini
# /etc/systemd/system/monitor-empleabilidad.service
[Unit]
Description=Monitor Empleabilidad Minera
Requires=docker.service
After=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/opt/monitor-empleabilidad
ExecStart=/usr/bin/docker compose up -d
ExecStop=/usr/bin/docker compose down
TimeoutStartSec=0

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now monitor-empleabilidad
```

---

## 📦 Opción C: PyPI / Local Development

**Para desarrollo, testing, o si prefieres pip install.**

### Instalación

```bash
# Desde PyPI (cuando esté publicado)
pip install monitor-empleabilidad-minera

# O desde source (desarrollo)
git clone https://github.com/ch0p11/TRABAJO-PRACTICA.git
cd TRABAJO-PRACTICA
pip install -e .[dev]  # Incluye ruff, mypy, pytest, pre-commit
```

### Configuración

```bash
cp .env.example .env
# Edita .env con TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID
```

### Comandos CLI

```bash
# Revisión normal (envía alertas, guarda estado)
monitor-empleabilidad

# Dry-run: muestra qué haría sin enviar ni guardar
monitor-empleabilidad --dry-run

# Test: envía mensaje de prueba a Telegram
monitor-empleabilidad --test

# Detecta chat_id (escribe /start al bot mientras espera)
monitor-empleabilidad --chat-id

# Re-seed: marca todo lo publicado como visto SIN alertar
monitor-empleabilidad --reseed

# Sin Gemini (solo reglas deterministas)
monitor-empleabilidad --no-gemini

# Sin mensaje de bienvenida en primer run
monitor-empleabilidad --no-start
```

### Variables de entorno (`.env`)

```bash
# Obligatorias para alertas
TELEGRAM_BOT_TOKEN=123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ
TELEGRAM_CHAT_ID=123456789

# Opcional: Gemini AI para mejor clasificación
GEMINI_API_KEY=AIzaSy...
GEMINI_MODEL=gemini-2.5-flash

# Opcional: límites por fuente (ver config.yaml)
COMPUTRABAJO_MAX_DETAILS=8
LINKEDIN_MAX_DETAILS=8
CHILETRABAJOS_PAGES=2
```

---

## ✅ Verificación post-instalación

Independiente del método, verifica:

1. **Mensaje de prueba recibido** en Telegram ✅
2. **Log sin errores** (ejecuta `--dry-run` y revisa output)
3. **Estado creado**: `state/seen.json` existe y se actualiza
4. **Workflow verde** en GitHub Actions (si usas esa opción)

---

## 🆘 Problemas comunes

| Problema | Solución |
|----------|----------|
| "Falta TELEGRAM_BOT_TOKEN" | Verifica secret en GitHub Actions o variable en `.env` |
| "Falta TELEGRAM_CHAT_ID" | Obtén con `@userinfobot` o `--chat-id` |
| "429 Too Many Requests" | LinkedIn rate-limited; espera o reduce `LINKEDIN_MAX_DETAILS` |
| Fuente falla intermitentemente | Normal: el monitor aísla fallos y continúa con otras fuentes |
| Alertas duplicadas | Deduplicación cross-source usa URL canónica + fingerprint título+empresa |
| Primera corrida avisa cosas viejas | `FIRST_RUN_ALERT_DAYS=7` (configurable) limita a última semana |

---

## 🎉 ¡Listo!

Ahora recibirás alertas en Telegram cuando aparezcan oportunidades de **trabajo junior/aprendiz/trainee en minería** para **Ingeniería Civil de Minas** en Chile.

**¿Sugerencias? ¿Nueva fuente? → [Abre un issue](https://github.com/ch0p11/TRABAJO-PRACTICA/issues/new/choose) o [lee CONTRIBUTING](../CONTRIBUTING.md).**