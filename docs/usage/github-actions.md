# GitHub Actions

El workflow principal (`.github/workflows/monitor.yml`) ejecuta el monitor **automáticamente 3 veces por hora** y permite ejecuciones manuales.

---

## ⏰ Cron Programado

```yaml
on:
  schedule:
    - cron: "11,31,51 * * * *"  # UTC: minutos 11, 31, 51 de cada hora
```

**Por qué esos minutos:**
- Evita el minuto 0 (saturación de GitHub Actions)
- 3x/hora = cada ~20 min
- Si GitHub retrasa/omite una corrida, la siguiente llega con pocos minutos de atraso
- Timezone: **UTC** (Chile UTC-3/UTC-4 según DST)

| UTC | Chile (Invierno UTC-4) | Chile (Verano UTC-3) |
|-----|------------------------|----------------------|
| 11  | 07:11                  | 08:11                |
| 31  | 07:31                  | 08:31                |
| 51  | 07:51                  | 08:51                |
| ... | ...                    | ...                  |
| 23:11 | 19:11                | 20:11                |

---

## 🎛️ Ejecución Manual (workflow_dispatch)

Ve a **Actions → Monitor Empleabilidad → Run workflow**

### Inputs disponibles

| Input | Tipo | Default | Descripción |
|-------|------|---------|-------------|
| `test_message` | boolean | `false` | Envía mensaje de prueba a Telegram al inicio |
| `dry_run` | boolean | `false` | Solo revisa y loguea, **no envía alertas, no guarda estado** |

### Casos de uso

| Situación | Inputs |
|-----------|--------|
| Verificar que todo funciona sin spamear | `dry_run: true` |
| Probar Telegram después de cambiar secrets | `test_message: true` |
| Simular corrida completa (ver qué alertaría) | `dry_run: true` + revisar logs |
| Forzar corrida inmediata (fuera de cron) | (sin inputs) |

---

## 🔐 Secrets Requeridos

**Settings → Secrets and variables → Actions → Secrets**

| Secret | Descripción | Dónde obtener |
|--------|-------------|---------------|
| `TELEGRAM_BOT_TOKEN` | Token de @BotFather | [@BotFather](https://t.me/BotFather) → `/newbot` |
| `TELEGRAM_CHAT_ID` | Tu chat ID (user o grupo) | [@userinfobot](https://t.me/userinfobot) o `--chat-id` |
| `GEMINI_API_KEY` | Opcional: Google AI Studio | [Google AI Studio](https://aistudio.google.com/) |

---

## ⚙️ Variables de Configuración (Recomendado)

**Settings → Secrets and variables → Actions → Variables**

| Variable | Default | Descripción |
|----------|---------|-------------|
| `GEMINI_MODEL` | `gemini-2.5-flash` | Modelo Gemini a usar |
| `COMPUTRABAJO_MAX_DETAILS` | `8` | Detalles Computrabajo por corrida |
| `LINKEDIN_MAX_DETAILS` | `8` | Detalles LinkedIn por corrida |
| `TRABAJANDO_MAX_DETAILS` | `8` | Detalles Trabajando.com por corrida |
| `TRABAJAENMINERIA_MAX_DETAILS` | `8` | Detalles TrabajaEnMineria por corrida |
| `CHILETRABAJOS_MAX_DETAILS` | `8` | Detalles Chiletrabajos por corrida |
| `FIRSTJOB_MAX_DETAILS` | `12` | Detalles FirstJob por corrida |
| `CHILETRABAJOS_PAGES` | `2` | Páginas listado Chiletrabajos |
| `FIRSTJOB_PAGES` | `2` | Páginas listado FirstJob |
| `BNE_PAGES` | `2` | Páginas listado BNE |
| `FIRST_RUN_ALERT_DAYS` | `7` | Días hacia atrás en primer run |

> **Ventaja de Variables vs Secrets:** Se ven en la UI, se editan sin re-deploy, no se ocultan en logs.

---

## 🔑 Permisos del Workflow

**Settings → Actions → General → Workflow permissions**

```
☑ Read and write permissions
☑ Allow GitHub Actions to create and approve pull requests
```

**Por qué `write`:** El workflow hace `git commit` y `git push` a `state/seen.json` para persistir el estado entre corridas.

---

## 📂 Estructura del Workflow

```yaml
jobs:
  check:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      1. Checkout (persist-credentials: true, fetch-depth: 0)
      2. Setup Python 3.12 + cache pip
      3. Install deps (requirements.txt)
      4. Test Telegram (si test_message)
      5. Ejecutar monitor.py (con env vars + inputs)
      6. Commit & push state/seen.json (si no dry_run)
```

### Step 5: Variables de entorno inyectadas

```yaml
env:
  TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
  TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
  GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
  GEMINI_MODEL: ${{ vars.GEMINI_MODEL }}
  STATE_FILE: state/seen.json
  FIRST_RUN_ALERT_DAYS: "7"
  PYTHONIOENCODING: utf-8
  # Variables de límites (vars.* o env vars)
```

### Step 6: Persistencia de estado

```bash
if [ -n "$(git status --porcelain state/seen.json)" ]; then
  git config user.name "github-actions[bot]"
  git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
  git add state/seen.json
  git commit -m "chore: actualizar estado del monitor [skip ci]"
  git pull --rebase --autostash origin "${GITHUB_REF_NAME}"
  git push
fi
```

- `[skip ci]` evita loop infinito de workflows
- `--rebase --autostash` maneja concurrencia (otra corrida puede haber pusheado antes)

---

## 📊 Logs y Debugging

### Ver logs de una corrida

1. **Actions → Monitor Empleabilidad → Click en corrida**
2. Expande step **`Revisar portal`**
3. Verás output como:

```
[2027-01-01 12:00:00Z] Revisando 12 fuentes de oportunidades mineras...
[2027-01-01 12:00:05Z] Fuente Chile País Minero: 3 aviso(s) nuevo(s)
[2027-01-01 12:00:08Z] Fuente Portal Minero: 0 aviso(s) nuevo(s) [sin novedades]
[2027-01-01 12:00:12Z] · [chiletrabajos:12345] MATCH tipo=aprendiz | Ingeniero Junior Mina | aprendiz/trainee/junior para perfil de ingeniería en minas
[2027-01-01 12:00:15Z] Alerta enviada a Telegram: [Chiletrabajos] Ingeniero Junior Mina
...
[2027-01-01 12:00:45Z] Listo. Fuentes OK: 12/12 | Nuevos revisados: 47 | alertas enviadas: 3 | sembrados: 0 | duplicados omitidos: 2 | antiguas omitidas: 5
```

### Métricas clave en logs

| Métrica | Qué significa |
|---------|---------------|
| `Fuentes OK: X/12` | Cuántas fuentes respondieron sin error |
| `Nuevos revisados` | Items no vistos procesados por clasificador |
| `alertas enviadas` | Matches reales enviados a Telegram |
| `sembrados en fuentes nuevas` | Items marcados como vistos sin alertar (fuentes nuevas en monitor con estado) |
| `duplicados omitidos` | Cross-source dedup (misma oferta en 2+ portales) |
| `antiguas omitidas en primer run` | Items > `FIRST_RUN_ALERT_DAYS` en primera corrida |
| `fuentes con error` | Lista de fuentes que fallaron (aisladas) |

---

## ⚠️ Troubleshooting Común

### "Permission denied (publickey)" al pushear estado

**Causa:** `persist-credentials: true` pero el token no tiene permisos write.
**Fix:** Settings → Actions → General → Workflow permissions → **Read and write permissions**

### "Nothing to commit" / estado no se actualiza

**Causa:** No hubo items nuevos, o todos eran duplicados/viejos.
**Fix:** Normal. Revisa `Nuevos revisados: 0` en logs.

### Workflow no se ejecuta en el cron

**Causa:** GitHub Actions puede omitir/retrasar crons en repos inactivos.
**Fix:** 
- Haz un push dummy cada pocos días, o
- Usa un workflow externo (cron-job.org, uptimerobot) que haga `POST /repos/{owner}/{repo}/actions/workflows/monitor.yml/dispatches`

### Timeout (10 min) en step "Revisar portal"

**Causa:** Demasiados detalles consultados (LinkedIn 429, muchas fuentes lentas).
**Fix:** Reduce variables `*_MAX_DETAILS` y `*_PAGES` en GitHub Variables.

### "fatal: not a git repository" en step "Guardar estado"

**Causa:** `fetch-depth: 0` faltante en checkout.
**Fix:** Verifica que el checkout tenga `fetch-depth: 0`.

---

## 🔄 Actualizar el Workflow

Si modificas `.github/workflows/monitor.yml`:

1. Commit y push a `main`
2. La próxima corrida programada usa la nueva versión
3. Para probar ya: **Actions → Monitor Empleabilidad → Run workflow**

---

## 📈 Métricas de GitHub Actions

| Métrica | Valor típico | Qué hacer si sube |
|---------|--------------|-------------------|
| Duración | 30-90 seg | Reduce `*_MAX_DETAILS` |
| Minutos/mes | ~150 (gratis: 2000/mes) | Muy por debajo del límite |
| Tasa éxito | >95% | Revisa fuentes con error frecuente |

> **Gratis en repos públicos:** 2000 min/mes en ubuntu-latest. Este workflow usa ~150 min/mes.