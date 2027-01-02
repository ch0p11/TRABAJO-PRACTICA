# Monitor de Empleabilidad Minera

**Monitor multi-fuente de trabajo junior/aprendiz/trainee en minería (Chile) → Telegram**

---

## 🎯 ¿Qué hace?

Este monitor revisa **12 fuentes de empleo** varias veces por hora y te envía una alerta a **Telegram** cuando detecta una oportunidad de **trabajo de entrada** (aprendiz, trainee, junior, programa de graduados, primer empleo o sin experiencia) para el perfil de **Ingeniería Civil en Minas / Ingeniería de Minas** en Chile.

## ✨ Características principales

| Característica | Descripción |
|----------------|-------------|
| 🔍 **12 fuentes** | Portales de empleo, bolsas públicas, medios mineros, LinkedIn |
| ⚡ **3 revisiones/hora** | GitHub Actions gratis en repos públicos (cron `11,31,51 * * * *`) |
| 🧠 **Clasificador inteligente** | Reglas deterministas + confirmación opcional con Gemini AI |
| 🔄 **Deduplicación cross-source** | No recibirás la misma oferta dos veces aunque venga de portales distintos |
| 📦 **Estado persistente** | Recuerda lo ya visto en `state/seen.json` (commit automático) |
| 🐳 **Docker listo** | `docker compose up -d` y a correr |
| 📦 **PyPI** | `pip install monitor-empleabilidad-minera` |
| 🔒 **Seguridad** | Secrets en GitHub, `.gitignore` protege `.env`, non-root en Docker |

## 🚀 Inicio rápido

### Opción A: GitHub Actions (recomendado, gratis)

1. **Forkea** este repositorio
2. Crea un **bot en Telegram** con [@BotFather](https://t.me/BotFather) → `/newbot` → guarda el `TELEGRAM_BOT_TOKEN`
3. Escribe `/start` a tu bot y obtén tu `TELEGRAM_CHAT_ID` con [@userinfobot](https://t.me/userinfobot) o `python monitor.py --chat-id`
4. En tu fork: **Settings → Secrets and variables → Actions → New repository secret**:
   - `TELEGRAM_BOT_TOKEN` (obligatorio)
   - `TELEGRAM_CHAT_ID` (obligatorio)
   - `GEMINI_API_KEY` (opcional, para IA)
5. **Settings → Actions → General → Workflow permissions** → *Read and write permissions*
6. **Actions → Monitor Empleabilidad → Run workflow** → ¡Listo!

### Opción B: Docker (VPS, Raspberry Pi, NAS)

```bash
git clone https://github.com/ch0p11/TRABAJO-PRACTICA.git
cd TRABAJO-PRACTICA
cp .env.example .env
# Edita .env con tus tokens
docker compose up -d
```

### Opción C: Local / PyPI

```bash
pip install monitor-empleabilidad-minera
# O: git clone ... && pip install -e .
cp .env.example .env
# Edita .env
monitor-empleabilidad --dry-run  # Prueba
monitor-empleabilidad            # Ejecuta
```

## 📚 Documentación

| Sección | Descripción |
|---------|-------------|
| [Guía rápida](quickstart.md) | Pasos detallados para cada opción de despliegue |
| [Configuración](config/env.md) | Variables de entorno, config.yaml, límites por fuente |
| [Uso](usage/cli.md) | CLI, GitHub Actions, Docker, desarrollo local |
| [Clasificación](classification/deterministic.md) | Reglas deterministas, Gemini AI, filtros personalizados |
| [Contribuir](contributing/new-source.md) | Agregar fuentes, mejorar clasificador, tests |

## 📊 Fuentes monitoreadas

| Fuente | Tipo | Qué aporta |
|--------|------|------------|
| Chile País Minero | WordPress REST API | Noticias y convocatorias mineras (solo junior/trainee) |
| Portal Minero | API pública con token | Ofertas laborales del portal |
| TrabajaEnMineria | Agregador JSON + JSON-LD | Avisos de Chiletrabajos y portales de empresas mineras |
| Chiletrabajos | HTML + JSON-LD | Trainee/aprendiz/graduado/junior en Chile |
| Computrabajo | HTML + JSON-LD | Minería, trainee, aprendiz, junior, sin experiencia |
| Laborum | API interna pública | Trabajos trainee/aprendiz/junior/sin experiencia |
| Trabajando.com | Nuxt SSR + API detalle | Minería y sin experiencia |
| LinkedIn | Búsqueda pública invitados | Puestos junior/trainee en Chile |
| FirstJob | Portal SSR primer empleo | Trainee, aprendiz, junior, primeros trabajos |
| BNE | API pública del Estado | Ofertas de la Bolsa Nacional de Empleo |
| ConTuTalento | WordPress CPT | Avisos de empleabilidad minera |
| Conecta CEIM | WordPress CPT | Ofertas del Centro de Entrenamiento Industrial y Minero |

## 🤝 Contribuir

¡Las contribuciones son bienvenidas! Especialmente:

- 🔌 **Nuevas fuentes** de empleo (mayor impacto)
- 🧠 **Mejoras al clasificador** (regex, heurísticas, prompts Gemini)
- 🧪 **Tests** para fuentes y clasificador
- 📝 **Documentación** y traducciones

Ver [Guía de contribución](contributing/new-source.md) y [Código de Conducta](https://github.com/ch0p11/TRABAJO-PRACTICA/blob/main/CODE_OF_CONDUCT.md).

## 📄 Licencia

[MIT License](https://github.com/ch0p11/TRABAJO-PRACTICA/blob/main/LICENSE) - Libre para uso personal y comercial.

## 🙋 Autor

**[@ch0p11](https://github.com/ch0p11)** - Ingeniero Civil de Minas, creado para automatizar mi propia búsqueda de primer trabajo.

---

⭐ **Si te sirve, dale una estrella al repo** - ayuda a que más gente lo encuentre.