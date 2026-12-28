# Monitor Empleabilidad · Chile País Minero → Telegram

Revisa **cada hora** la sección [Empleabilidad](https://chilepaisminero.com/category/trabajo-y-capacitacion/)
de Chile País Minero y envía una alerta a Telegram cuando aparece una publicación nueva de:

- 🎓 **Práctica profesional / memoria** para Ingeniería Civil en Minas (o carreras de ingeniería en minas).
- 🧑‍🏭 **Aprendiz / trainee / sin experiencia / programa de graduados** en minería.

Corre en **GitHub Actions** (gratis en repos públicos; en privados consume minutos del plan, ~24 ejecuciones/día).

## Estructura

```
monitor-empleabilidad/
├─ monitor.py                     # script principal
├─ requirements.txt
├─ .env.example                   # variables para probar en local
├─ state/seen.json                # historial de publicaciones ya vistas (se commitea solo)
└─ .github/workflows/monitor.yml  # workflow: cron cada hora + ejecución manual
```

## 1. Configurar Telegram (una sola vez)

1. Abre Telegram y busca tu bot: **[@trabajoworkbot_bot](https://t.me/trabajoworkbot_bot)**.
2. Envíale `/start` (o cualquier mensaje).
3. Averigua tu `TELEGRAM_CHAT_ID` con cualquiera de estas opciones:
   - En local: `python monitor.py --chat-id` (queda esperando tu mensaje y muestra el ID), o
   - Escríbele a [@userinfobot](https://t.me/userinfobot) y copia tu `Id`, o
   - Deja el secreto `TELEGRAM_CHAT_ID` vacío: el script intenta detectarlo con `getUpdates`.

> ⚠️ **Importante:** el token del bot que compartiste en el chat ya no es secreto. Cuando todo
> funcione, revócalo en @BotFather con `/revoke` y actualiza el secreto `TELEGRAM_BOT_TOKEN`
> (y tu `.env` local). Nunca escribas el token directamente en el repositorio.

## 2. Subir a GitHub y configurar secretos

1. Crea un repositorio en GitHub (privado o público) y sube esta carpeta:

   ```bash
   cd monitor-empleabilidad
   git init
   git add .
   git commit -m "Monitor de oportunidades Chile Pais Minero"
   git branch -M main
   git remote add origin https://github.com/TU_USUARIO/TU_REPO.git
   git push -u origin main
   ```

   Verifica que `.env` **no** se suba (está en `.gitignore`; usa `.env.example` como guía).

2. En GitHub: **Settings → Secrets and variables → Actions → New repository secret**:

   | Secreto | Obligatorio | Valor |
   |---|---|---|
   | `TELEGRAM_BOT_TOKEN` | Sí | Token de @BotFather |
   | `TELEGRAM_CHAT_ID` | Sí | Tu chat_id (ver paso 1) |
   | `GEMINI_API_KEY` | No (recomendado) | API key de [Google AI Studio](https://aistudio.google.com/apikey) |

   Con `GEMINI_API_KEY` la clasificación y el resumen los hace Gemini; sin ella se usan
   reglas por palabras clave (más estrictas, pueden omitir algunas convocatorias genéricas).

   Opcional: en **Settings → Secrets and variables → Actions → Variables** puedes definir
   `GEMINI_MODEL` (por defecto `gemini-2.5-flash`).

3. Verifica los permisos del workflow: **Settings → Actions → General → Workflow permissions**
   debe estar en **Read and write permissions** (el workflow necesita hacer commit de
   `state/seen.json` para recordar lo ya visto).

4. Prueba: pestaña **Actions → Monitor Empleabilidad → Run workflow**, marca
   **“Enviar mensaje de prueba a Telegram”** y ejecuta. Debes recibir el mensaje de prueba
   y, en la primera corrida, el aviso de “Monitor activo”.

5. Listo: el cron `0 * * * *` lo ejecutará cada hora en punto (UTC).

## 3. Ejecutar en local (opcional)

```bash
pip install -r requirements.txt
cp .env.example .env   # completa TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID y (opcional) GEMINI_API_KEY

python monitor.py                 # revisión real (envía y guarda estado)
python monitor.py --dry-run       # muestra en pantalla lo que haría, sin enviar ni guardar
python monitor.py --test          # envía un mensaje de prueba a Telegram
python monitor.py --chat-id       # detecta tu chat_id cuando le escribes al bot
python monitor.py --reseed        # marca lo publicado como visto sin alertar
python monitor.py --no-gemini     # ignora GEMINI_API_KEY y usa solo reglas
```

## Cómo funciona

- **Fuente:** API REST pública de WordPress (sin login, sin cookies ni tokens):
  - `GET /wp-json/wp/v2/categories?slug=trabajo-y-capacitacion` → categoría **id 100 “Empleabilidad”**.
  - `GET /wp-json/wp/v2/posts?categories=100&per_page=50&page=N&_fields=...` → últimas publicaciones.
  - En cada corrida se pide la página 1 y se sigue paginando solo si todas son nuevas
    (hasta 4 páginas), deteniéndose en la primera publicación ya vista.
- **Prefiltro determinista** (`monitor.py`): detecta señales de práctica/memoria o de
  aprendiz/trainee/sin experiencia/graduados, exige contexto minero y descarta falsos
  positivos típicos (“mejores prácticas”, “prácticas operacionales”, “formación práctica”…).
- **Clasificación:**
  - Con `GEMINI_API_KEY`: solo los candidatos del prefiltro pasan a Gemini, que confirma
    si es una convocatoria abierta relevante, el tipo (`practica` / `aprendiz`) y redacta
    un resumen de 1–2 frases. Si Gemini falla, se usan las reglas deterministas.
  - Sin `GEMINI_API_KEY`: deciden las reglas deterministas (exigen mención explícita de
    la carrera de minas o lista de carreras donde aparezca “minas”).
- **Estado:** `state/seen.json` guarda los IDs ya procesados. El workflow lo commitea solo
  cuando hubo publicaciones nuevas; si no, no genera ruido.
- **Primera corrida:** todas las publicaciones recientes se marcan como vistas; solo se
  alertan coincidencias publicadas en los últimos `FIRST_RUN_ALERT_DAYS` (7) días para no
  enviar avisos atrasados.
- **Mensajes:** HTML de Telegram con tipo, título, fecha, resumen y enlace. Si un envío
  falla, esa publicación no se marca como vista y se reintenta en la hora siguiente.

## Notas y limitaciones

- GitHub Actions puede retrasar las ejecuciones programadas (minutos, a veces más) en horas
  de alta demanda; no es un cron exacto al segundo.
- En repos públicos, GitHub desactiva los workflows programados tras 60 días sin actividad
  en el repo; si eso pasa, reactívalo desde la pestaña Actions. Los commits de estado
  cuando hay alertas cuentan como actividad.
- El token de Telegram y la API key de Gemini son secretos: van solo en *Secrets* y en tu
  `.env` local (ignorado por git).
- Respeta los términos de uso del sitio: el monitor hace 1–2 peticiones por hora
  (hasta 5 si estuvo mucho tiempo detenido).

## Autor

- [@ch0p11](https://github.com/ch0p11) · [Repositorio TRABAJO-PRACTICA](https://github.com/ch0p11/TRABAJO-PRACTICA)
