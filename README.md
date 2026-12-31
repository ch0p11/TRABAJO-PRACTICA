# Monitor de trabajo junior en minería → Telegram

Revisa varias veces por hora **12 fuentes de empleo, bolsas públicas y medios mineros** y
envía una alerta a Telegram cuando aparece un aviso nuevo de **trabajo de entrada**
(aprendiz, trainee, junior, programa de graduados, primer empleo o sin experiencia)
relevante para un egresado de **Ingeniería Civil en Minas / Ingeniería de Minas** en Chile.

> 📌 **Desde el 31 de diciembre de 2026 el monitor ya no busca prácticas ni memorias**: el
> usuario ya encontró su práctica. Las alertas de práctica profesional, practicante, memoria
> o internship están desactivadas (la clasificación las descarta aunque sean de minas).

- 🧑‍🏭 **Aprendiz / trainee / junior / programa de graduados / primer empleo / sin experiencia**
  solo cuando el aviso apunta a un **puesto de ingeniería en minería** (carrera de minas
  explícita o perfil de ingeniería sin otra carrera excluyente).

La regla de fondo es: **cualquier área de la minería, pero el puesto debe ser para un
ingeniero civil de minas**. Por eso, aunque el aviso mencione minería, se descartan guardias
y vigilantes, operadores, mantenedores, técnicos, choferes, ayudantes, oficios, personal de
aseo, RRHH/capacitación, analistas de datos, prevención, logística y puestos de otras
ingenierías (mecánica, eléctrica, industrial, química, geología, metalurgia, etc.), salvo que
el propio aviso incluya también la carrera de Ingeniería (Civil) en Minas.

El sesgo es **precisión primero**: se descartan noticias de personas ya contratadas, cargos
con experiencia o jefaturas y artículos o guías. Las listas de
carreras se leen en el texto completo del aviso (muchas convocatorias las publican solo en el
cuerpo o en el detalle), y una mención explícita a la carrera de minas tiene prioridad sobre
las demás carreras de una lista.

Corre en **GitHub Actions** (gratis en repos públicos; en privados consume minutos del plan).
El workflow se ejecuta **3 veces por hora** en minutos fuera de punto (`11`, `31` y `51` UTC)
para que, aunque GitHub retrase u omita alguna corrida programada, las alertas sigan llegando
con pocos minutos de atraso. También se puede lanzar a mano.

## Fuentes revisadas

| Fuente | Tipo | Qué aporta |
|---|---|---|
| Chile País Minero | API pública de WordPress | Noticias y convocatorias de empleabilidad minera (solo se alertan entradas junior/trainee) |
| Portal Minero | API pública con token embebido | Ofertas laborales del portal |
| TrabajaEnMineria | Agregador JSON + detalle JSON-LD | Avisos de Chiletrabajos y portales de empresas mineras |
| Chiletrabajos | Búsqueda HTML + detalle JSON-LD | Trainee/aprendiz/graduado/junior en Chile (búsqueda directa) |
| Computrabajo | HTML + detalle JSON-LD | Minería, trainee, aprendiz, junior y sin experiencia |
| Laborum | API interna pública | Trabajos trainee/aprendiz/junior/sin experiencia (minería y general) |
| Trabajando.com | HTML + API de detalle | Minería y sin experiencia |
| LinkedIn | Búsqueda pública de invitados | Puestos junior/trainee en Chile |
| FirstJob | Portal SSR de primer empleo | Trainee, aprendiz, junior y primeros trabajos |
| Bolsa Nacional de Empleo (BNE) | API pública del Estado | Ofertas de la BNE (incluye avisos de otros portales) |
| ConTuTalento | WordPress (CPT laboral) | Avisos de empleabilidad minera |
| Conecta CEIM | WordPress (CPT job-listings) | Ofertas del Centro de Entrenamiento Industrial y Minero |

Cada fuente está aislada en `sources.py`: si una falla (caída, cambio de formato, bloqueo),
las demás siguen funcionando y el error queda en el log.

## Estructura

```
monitor-empleabilidad/
├─ monitor.py                     # clasificador, estado, deduplicación, Telegram y CLI
├─ sources.py                     # adaptadores de las 9 fuentes
├─ requirements.txt
├─ .env.example                   # variables para probar en local
├─ state/seen.json                # estado: vistos, fuentes inicializadas y huellas (se commitea solo)
└─ .github/workflows/monitor.yml  # cron 3 veces/hora + ejecución manual
```

## 1. Configurar Telegram (una sola vez)

1. Abre Telegram y busca tu bot: **[@trabajoworkbot_bot](https://t.me/trabajoworkbot_bot)**.
2. Envíale `/start` (o cualquier mensaje).
3. Averigua tu `TELEGRAM_CHAT_ID` con cualquiera de estas opciones:
   - En local: `python monitor.py --chat-id` (queda esperando tu mensaje y muestra el ID), o
   - Escríbele a [@userinfobot](https://t.me/userinfobot) y copia tu `Id`, o
   - Deja el secreto `TELEGRAM_CHAT_ID` vacío: el script intenta detectarlo con `getUpdates`.

> ⚠️ **Importante:** si compartiste el token del bot en un chat, ya no es secreto. Revócalo
> en @BotFather con `/revoke` y actualiza el secreto `TELEGRAM_BOT_TOKEN` (y tu `.env` local).
> Nunca escribas el token directamente en el repositorio.

## 2. Subir a GitHub y configurar secretos

1. Crea un repositorio en GitHub (público o privado) y sube esta carpeta:

   ```bash
   cd monitor-empleabilidad
   git init
   git add .
   git commit -m "Monitor de oportunidades mineras multi-fuente"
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
   | `GEMINI_API_KEY` | No | API key de [Google AI Studio](https://aistudio.google.com/apikey) |

   - Con `GEMINI_API_KEY`, los candidatos que pasan el prefiltro se confirman con Gemini
     (`gemini-2.5-flash` por defecto), que además redacta el resumen. Si Gemini falla o no hay
     clave, deciden las reglas deterministas (más estrictas).
   - Opcional: en **Settings → Secrets and variables → Actions → Variables** puedes definir
     `GEMINI_MODEL` y los topes de páginas de detalle por corrida:
     `COMPUTRABAJO_MAX_DETAILS`, `LINKEDIN_MAX_DETAILS`, `TRABAJANDO_MAX_DETAILS`,
     `TRABAJAENMINERIA_MAX_DETAILS`, `CHILETRABAJOS_MAX_DETAILS`,
     `FIRSTJOB_MAX_DETAILS` y las páginas de listado `CHILETRABAJOS_PAGES`,
     `FIRSTJOB_PAGES`, `BNE_PAGES` (por defecto 2; detalles 8-12).

3. Verifica los permisos del workflow: **Settings → Actions → General → Workflow permissions**
   debe estar en **Read and write permissions** (el workflow commitea `state/seen.json` para
   recordar lo ya visto y no repetir alertas).

4. Prueba: pestaña **Actions → Monitor Empleabilidad → Run workflow**. Puedes marcar
   **“Enviar mensaje de prueba a Telegram”** para recibir un mensaje de prueba y usar
   **“Solo revisar y mostrar en el log”** (`dry_run`) para simular sin enviar ni guardar estado.

5. Listo: el cron `11,31,51 * * * *` revisa las fuentes 3 veces por hora (UTC).

## 3. Ejecutar en local (opcional)

```bash
pip install -r requirements.txt
cp .env.example .env   # completa TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID y (opcional) GEMINI_API_KEY

python monitor.py                 # revisión real (envía y guarda estado)
python monitor.py --dry-run       # muestra en pantalla lo que haría, sin enviar ni guardar
python monitor.py --test          # envía un mensaje de prueba a Telegram
python monitor.py --chat-id       # detecta tu chat_id cuando le escribes al bot
python monitor.py --reseed        # marca todo lo publicado como visto sin alertar
python monitor.py --no-gemini     # ignora GEMINI_API_KEY y usa solo reglas
```

Para probar sin tocar el estado real ni enviar mensajes, apunta `STATE_FILE` a un archivo
temporal y usa `--dry-run` (por ejemplo en PowerShell:
`$env:STATE_FILE="$env:TEMP\prueba_seen.json"; python monitor.py --dry-run --no-gemini`).

## Cómo funciona

- **Obtención (`sources.py`):** cada fuente devuelve avisos normalizados (id, título, empresa,
  ubicación, texto, fechas, enlace) y omite los ya vistos. En varias fuentes (Computrabajo,
  Trabajando.com, LinkedIn, TrabajaEnMineria, Chiletrabajos y FirstJob) se consulta la página
  de detalle solo a unos pocos candidatos por corrida (tope configurable, por defecto 8-12)
  para leer la descripción completa, el JSON-LD `JobPosting` o el texto de la ficha; se
  priorizan los que tienen pinta minera. LinkedIn espacia las consultas y se detiene si
  responde `429`. La BNE usa su API JSON pública (`/api/ofertas/busqueda`) y no necesita
  detalle.
- **Solo trabajo de entrada:** las búsquedas de práctica/memoria se quitaron de los
  adaptadores (slugs/queries) y la clasificación nunca devuelve `tipo="practica"` relevante:
  aunque un aviso de práctica sea de Ingeniería en Minas, se registra como “práctica/memoria
  desactivada” y no alerta.
- **Prefiltro y clasificación determinista (`monitor.py`):** detecta señales de
  aprendiz/trainee/junior/graduados/primer empleo/sin experiencia; exige contexto minero y
  perfil de ingeniería de minas. El contexto minero real (minería, faena, cobre, empresas
  mineras…) es distinto de la palabra “minas” dentro de una lista de carreras: una consultora
  genérica que lista “ingeniería civil (industrial, minas, mecánica…)” no cuenta como aviso
  minero, mientras que una empresa minera con esa misma lista sí. Se descartan falsos
  positivos típicos (avisos “Junior / Senior”, guardias, operadores, técnicos y títulos de
  carreras ajenas). Proveedores de equipos (Finning, Komatsu, Weir, Metso, Sandvik, Epiroc) no
  aportan contexto minero por sí solos: sus programas suelen ser de mecánica/industrial, y un
  puesto real de ingeniería en minas en esas empresas entra por la mención explícita de la
  carrera.
- **Estreno de fuentes nuevas:** cuando se agrega una fuente a un monitor que ya tiene estado,
  por defecto sus avisos actuales se siembran sin alertar. Las fuentes nuevas de esta versión
  (`chiletrabajos`, `firstjob`, `bne`, ver `CATCHUP_SOURCES`) sí revisan su primera carga para
  que el usuario reciba las ofertas de entrada vigentes; después quedan marcadas como
  inicializadas y se comportan como el resto.
- **Gemini (opcional):** solo los candidatos que pasan el prefiltro se envían a Gemini. Si
  Gemini responde `relevante=false`, se descarta; si Gemini falla, se usa la regla
  determinista.
- **Estado v2 (`state/seen.json`):**
  - `seen`: claves `fuente:id` → fecha GMT. Se poda a los 15.000 más recientes.
  - `initialized_sources`: fuentes ya activadas. Una fuente nueva en un monitor que ya
    tenía estado se **siembra** (sus avisos actuales se marcan vistos sin alertar) para
    evitar una avalancha de alertas atrasadas.
  - `alert_fingerprints`: huellas de URL y de título+empresa+ubicación para no alertar dos
    veces el mismo aviso publicado en fuentes distintas.
  - El formato v1 (solo Chile País Minero, IDs numéricos) se migra solo a v2.
- **Primera corrida (estado vacío):** se marcan como vistos los avisos con más de
  `FIRST_RUN_ALERT_DAYS` (7) días y se alertan solo los recientes; se envía una vez el aviso
  “Monitor activo”.
- **Mensajes:** HTML de Telegram con tipo, título, empresa, ubicación, fecha, resumen, fuente
  y enlace. Si un envío falla, ese aviso no se marca como visto y se reintenta en la próxima
  corrida.
- **Estado en GitHub:** el workflow commitea `state/seen.json` solo cuando cambió; si no hubo
  novedades, no genera ruido.

## Notas y limitaciones

- El cron de GitHub Actions es *best-effort*: puede retrasar u omitir corridas en horas de
  alta demanda. Por eso hay 3 pasadas por hora en minutos fuera de punto; no es un cron exacto
  al segundo. La deduplicación y el estado evitan alertas repetidas entre pasadas.
- En repos públicos, GitHub desactiva los workflows programados tras 60 días sin actividad
  en el repo; si eso pasa, reactívalo desde la pestaña Actions.
- Las bolsas de empleo cambian su HTML o limitan peticiones sin aviso; si una fuente deja de
  funcionar, revisa el log de la corrida y ajústala en `sources.py` sin afectar a las demás.
- El token de Telegram y la API key de Gemini son secretos: van solo en *Secrets* y en tu
  `.env` local (ignorado por git).
- Respeta los términos de uso de cada sitio: el monitor hace unas pocas decenas de peticiones
  por pasada y no usa logins ni cookies de cuentas.

## Autor

- [@ch0p11](https://github.com/ch0p11) · [Repositorio TRABAJO-PRACTICA](https://github.com/ch0p11/TRABAJO-PRACTICA)
