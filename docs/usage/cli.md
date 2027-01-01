# Referencia CLI

```bash
monitor-empleabilidad [OPCIONES]
# o: python monitor.py [OPCIONES]
```

---

## 📋 Opciones

| Opción | Corta | Descripción |
|--------|-------|-------------|
| `--dry-run` | | Simulación: muestra alertas en consola, **no envía a Telegram, no guarda estado** |
| `--test` | | Envía **mensaje de prueba** a Telegram (verifica token + chat_id) |
| `--chat-id` | | **Detecta tu chat_id**: espera mensaje al bot, muestra ID al recibir |
| `--wait` | | Segundos de espera para `--chat-id` (default: 120) |
| `--reseed` | | **Re-seed**: marca todo lo publicado como visto **sin alertar** (para fuentes nuevas) |
| `--no-gemini` | | **Ignora GEMINI_API_KEY**: usa solo reglas deterministas |
| `--no-start` | | **Omite mensaje de bienvenida** en primer run real |
| `--help` | `-h` | Muestra ayuda y sale |

---

## 🎯 Casos de uso comunes

### 1. Primera vez / Testing local

```bash
# 1. Configura .env
cp .env.example .env
nano .env  # Pon TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID

# 2. Detecta chat_id si no lo tienes
python monitor.py --chat-id
# Espera... escribe /start a tu bot en Telegram
# Output: TELEGRAM_CHAT_ID=123456789

# 3. Test de conectividad
python monitor.py --test
# Deberías recibir: "✅ Prueba del monitor..."

# 4. Dry-run (simulación completa)
python monitor.py --dry-run
# Output: revisa 12 fuentes, muestra MATCH/NO MATCH, imprime alertas formateadas
```

### 2. Desarrollo / Debug

```bash
# Solo reglas deterministas (rápido, sin API key)
python monitor.py --dry-run --no-gemini

# Con STATE_FILE temporal (no toca tu estado real)
STATE_FILE=/tmp/test_seen.json python monitor.py --dry-run --no-gemini

# Ver logs detallados (ya los imprime por defecto)
# Timestamps UTC, contadores finales por fuente
```

### 3. Agregar fuente nueva / Resetear estado

```bash
# Marca todo lo actual como visto SIN alertar
# Útil cuando agregas fuentes nuevas a un monitor ya corriendo
python monitor.py --reseed

# Combina con dry-run para ver qué se sembraría
python monitor.py --reseed --dry-run
```

### 4. Producción (GitHub Actions / Docker / systemd)

```bash
# Ejecución normal: envía alertas, guarda estado
python monitor.py

# En GitHub Actions el workflow maneja todo:
# - Inyecta secrets como env vars
# - Ejecuta python monitor.py
# - Commitea state/seen.json si cambió
```

---

## 🔧 Variables de entorno que afectan CLI

| Variable | Efecto en CLI |
|----------|---------------|
| `TELEGRAM_BOT_TOKEN` | Requerido para `--test`, `--chat-id`, ejecución normal |
| `TELEGRAM_CHAT_ID` | Requerido para `--test`, ejecución normal (auto-detecta si falta) |
| `GEMINI_API_KEY` | Habilita Gemini (salvo `--no-gemini`) |
| `GEMINI_MODEL` | Modelo Gemini a usar (default: `gemini-2.5-flash`) |
| `STATE_FILE` | Ruta archivo estado (default: `state/seen.json`) |
| `FIRST_RUN_ALERT_DAYS` | Días hacia atrás en primer run (default: 7) |
| `PYTHONIOENCODING` | Forza UTF-8 (importante en Windows) |

---

## 📤 Códigos de salida

| Código | Significado |
|--------|-------------|
| `0` | Éxito |
| `1` | Error general (fuente falló, no se pudo enviar, etc.) |
| `2` | Config inválida (falta token, etc.) |
| `130` | Interrumpido (Ctrl+C / SIGINT) |

---

## 🐳 Docker CLI

```bash
# Todos los comandos arriba funcionan igual dentro del container
docker compose run --rm monitor python monitor.py --test
docker compose run --rm monitor python monitor.py --dry-run --no-gemini
docker compose run --rm monitor python monitor.py --chat-id
docker compose run --rm monitor python monitor.py --reseed

# Override env vars en one-off
docker compose run --rm -e TELEGRAM_BOT_TOKEN=xxx -e TELEGRAM_CHAT_ID=yyy monitor python monitor.py --test
```

---

## 📦 PyPI / Instalación global

```bash
# Si instalaste via pip install monitor-empleabilidad-minera
monitor-empleabilidad --help
monitor-empleabilidad --dry-run
monitor-empleabilidad --test
# ... igual que python monitor.py
```

---

## 💡 Tips y trucos

### Ver qué fuentes fallan sin ejecutar todo

```bash
# El log muestra al final:
# "Fuentes OK: 11/12 | ... | fuentes con error: LinkedIn"
# Ejecuta dry-run para ver errores sin side effects
python monitor.py --dry-run 2>&1 | grep -E "(ERROR|OK|fuente)"
```

### Filtrar salida solo a alertas (dry-run)

```bash
python monitor.py --dry-run 2>&1 | grep -A 20 "ALERTA (dry-run)"
```

### Ejecutar solo una fuente (debug)

```python
# En Python REPL o script temporal
from sources import SOURCES, build_http_session
from monitor import load_state, DEFAULT_STATE_FILE

sess = build_http_session()
state, _ = load_state(DEFAULT_STATE_FILE)
known = {k.split(":")[1] for k in state["seen"] if k.startswith("chiletrabajos:")}

source = next(s for s in SOURCES if s["id"] == "chiletrabajos")
items = source["fetch"](sess, known, {"enrich": True})
print(f"Chiletrabajos: {len(items)} items")
for it in items[:3]:
    print(f"  - {it['title']} @ {it['company']}")
```

### Profiling de rendimiento

```bash
# CPU profile
python -m cProfile -o profile.stats monitor.py --dry-run --no-gemini
# Analiza: python -c "import pstats; p=pstats.Stats('profile.stats'); p.sort_stats('cumulative').print_stats(20)"
```

---

## 🆘 Troubleshooting CLI

| Síntoma | Causa probable | Solución |
|---------|----------------|----------|
| `ModuleNotFoundError: sources` | Ejecutando desde directorio equivocado | `cd` a la raíz del repo / usa `pip install -e .` |
| `Falta TELEGRAM_BOT_TOKEN` | Variable no definida | Exporta en shell o pon en `.env` |
| `Falta TELEGRAM_CHAT_ID` | No detectado auto | Usa `--chat-id` o `@userinfobot` |
| `TelegramError: 400 Bad Request: chat not found` | Chat ID incorrecto | Verifica con `@userinfobot` |
| `Gemini falló: 429` | Rate limit Gemini | Espera o usa `--no-gemini` |
| `SourceError: HTTP 403` | Bloqueo anti-bot | La fuente falla aislada; reintenta en próxima corrida |
| `UnicodeEncodeError` en Windows | Encoding consola | `set PYTHONIOENCODING=utf-8` o `chcp 65001` |