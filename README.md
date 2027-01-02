# Monitor de Empleabilidad Minera

[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Build Status](https://github.com/ch0p11/TRABAJO-PRACTICA/actions/workflows/ci.yml/badge.svg)](https://github.com/ch0p11/TRABAJO-PRACTICA/actions/workflows/ci.yml)
[![Monitor](https://github.com/ch0p11/TRABAJO-PRACTICA/actions/workflows/monitor.yml/badge.svg)](https://github.com/ch0p11/TRABAJO-PRACTICA/actions/workflows/monitor.yml)
[![Code style: ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Types: mypy](https://img.shields.io/badge/types-mypy-blue.svg)](https://github.com/microsoft/pyright)
[![GitHub Forks](https://img.shields.io/github/forks/ch0p11/TRABAJO-PRACTICA?style=social)](https://github.com/ch0p11/TRABAJO-PRACTICA/network/members)
[![Star History](https://api.star-history.com/svg?repos=ch0p11/TRABAJO-PRACTICA&type=Date)](https://star-history.com/#ch0p11/TRABAJO-PRACTICA&Date)

**Monitor multi-fuente de trabajo junior/aprendiz/trainee en minería (Chile) → Telegram**

> Revisa **12 fuentes** varias veces por hora y alerta por Telegram cuando detecta oportunidades de **trabajo de entrada** (aprendiz, trainee, junior, programa de graduados, primer empleo, sin experiencia) para el perfil de **Ingeniería Civil en Minas / Ingeniería de Minas** en Chile.

---

## 🎯 Demo

> **Capturas de demostración pendientes** — Para ver cómo lucen las alertas y el modo dry-run:
>
> - **Alerta Telegram**: Ejecuta `python monitor.py --test` y captura el mensaje en Telegram
> - **Dry-run**: Ejecuta `python monitor.py --dry-run --no-gemini` y captura la salida en terminal
>
> Guarda las capturas en `assets/demo-alert.png` y `assets/demo-dryrun.png` (recomendado: 800px de ancho).
>
> Ver guía completa en [assets/README.md](assets/README.md).

---

## ✨ Características Principales

| Feature | Descripción |
|---------|-------------|
| 🔍 **12 Fuentes** | Portales de empleo, bolsas públicas, medios mineros, LinkedIn |
| ⚡ **3 revisiones/hora** | GitHub Actions gratis (cron `11,31,51 * * * *` UTC) |
| 🧠 **Clasificador Híbrido** | Reglas deterministas (precisión) + Gemini AI opcional (recall + resúmenes) |
| 🔄 **Deduplicación Cross-Source** | No alerta duplicados aunque la oferta esté en múltiples portales |
| 📦 **Estado Persistente** | `state/seen.json` versionado, commit automático en Actions |
| 🐳 **Docker Ready** | `docker compose up -d` en VPS, Raspberry Pi, NAS, Synology |
| 🔒 **Seguridad** | Secrets en GitHub, `.gitignore` protege `.env`, non-root en Docker |
| 📚 **Documentación** | Guías en [`docs/`](docs/) y MkDocs |

---

## 📊 Fuentes Monitoreadas

| # | Fuente | Tipo | Qué Aporta | Detalles |
|---|--------|------|------------|----------|
| 1 | **Chile País Minero** | WordPress REST API | Noticias y convocatorias mineras (solo junior/trainee) | No |
| 2 | **Portal Minero** | API + Token embebido | Ofertas laborales del portal | No |
| 3 | **TrabajaEnMineria** | Agregador JSON + JSON-LD | Avisos de Chiletrabajos y portales de empresas mineras | Sí (8) |
| 4 | **Chiletrabajos** | HTML + JSON-LD | Trainee/aprendiz/graduado/junior en Chile | Sí (8) |
| 5 | **Computrabajo** | HTML + JSON-LD | Minería, trainee, aprendiz, junior, sin experiencia | Sí (8) |
| 6 | **Laborum** | API interna pública | Trabajos trainee/aprendiz/junior/sin experiencia | No |
| 7 | **Trabajando.com** | Nuxt SSR + API detalle | Minería y sin experiencia | Sí (8) |
| 8 | **LinkedIn** | Búsqueda pública invitados | Puestos junior/trainee en Chile | Sí (8) |
| 9 | **FirstJob** | Portal SSR primer empleo | Trainee, aprendiz, junior, primeros trabajos | Sí (12) |
| 10 | **BNE** | API pública del Estado | Ofertas de la Bolsa Nacional de Empleo | No |
| 11 | **ConTuTalento** | WordPress CPT | Avisos de empleabilidad minera | No |
| 12 | **Conecta CEIM** | WordPress CPT | Ofertas del Centro de Entrenamiento Industrial y Minero | No |

> **Detalles (Sí/Nº):** Si consulta el detalle completo (JSON-LD, API, HTML) para mejorar clasificación. El número = máx. por corrida (`*_MAX_DETAILS`).

---

## 🚀 Inicio Rápido

### Opción A: GitHub Actions (Recomendado, Gratis)

[![Deploy to GitHub](https://img.shields.io/badge/Deploy%20to-GitHub%20Actions-blue?logo=github)](https://github.com/ch0p11/TRABAJO-PRACTICA/fork)

1. **Forkea** este repo → [Fork](https://github.com/ch0p11/TRABAJO-PRACTICA/fork)
2. **Crea Bot Telegram** → [@BotFather](https://t.me/BotFather) → `/newbot` → guarda `TELEGRAM_BOT_TOKEN`
3. **Obtén Chat ID** → [@userinfobot](https://t.me/userinfobot) → `/start` → copia `Id`
4. **Configura Secrets** → Settings → Secrets and variables → Actions:
   - `TELEGRAM_BOT_TOKEN` (obligatorio)
   - `TELEGRAM_CHAT_ID` (obligatorio)
   - `GEMINI_API_KEY` (opcional, [Google AI Studio](https://aistudio.google.com/))
5. **Permisos Workflow** → Settings → Actions → General → **Read and write permissions**
6. **¡Prueba!** → Actions → Monitor Empleabilidad → Run workflow → ✅ Test message

### Opción B: Docker (VPS, Raspberry Pi, NAS)

```bash
git clone https://github.com/ch0p11/TRABAJO-PRACTICA.git
cd TRABAJO-PRACTICA
cp .env.example .env
nano .env  # TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
docker compose up -d
docker compose logs -f
```

### Opción C: Instalación Local / Desarrollo

```bash
git clone https://github.com/ch0p11/TRABAJO-PRACTICA.git
cd TRABAJO-PRACTICA
python -m venv .venv && source .venv/bin/activate
pip install -e .[dev]
cp .env.example .env
# Edita .env con tus credenciales
python monitor.py --dry-run  # Test
python monitor.py            # Ejecuta
```

---

## 📖 Documentación

| Guía | Descripción |
|------|-------------|
| [Inicio Rápido](docs/quickstart.md) | Pasos detallados para cada opción de despliegue |
| [Configuración](docs/config/env.md) | Variables de entorno, config.yaml, límites por fuente |
| [CLI Reference](docs/usage/cli.md) | Todos los comandos: `--dry-run`, `--test`, `--chat-id`, `--reseed` |
| [GitHub Actions](docs/usage/github-actions.md) | Cron, workflow_dispatch, secrets, variables, troubleshooting |
| [Docker](docs/usage/docker.md) | docker-compose, healthcheck, systemd, Portainer, Kubernetes |
| [Clasificación Determinista](docs/classification/deterministic.md) | Regex, pipeline de decisión, casos de prueba |
| [Gemini AI](docs/classification/gemini.md) | Prompt, configuración, costos, troubleshooting |
| [Filtros Personalizados](docs/classification/custom-filters.md) | Adaptar a tu perfil sin tocar código |
| [Agregar Fuente](docs/contributing/new-source.md) | Guía completa para contribuir nuevas fuentes |
| [Mejorar Clasificador](docs/contributing/classifier.md) | Metodología segura para modificar regex |
| [Testing](docs/contributing/testing.md) | Unitarios, mocks, integración, TDD |

> **Nota:** La documentación se genera con MkDocs. Ejecuta `mkdocs serve` para verla localmente.

---

## ⚙️ CLI Reference

```bash
monitor-empleabilidad [OPCIONES]
# o: python monitor.py [OPCIONES]

--dry-run       Simulación: muestra alertas en consola, NO envía a Telegram, NO guarda estado
--test          Envía mensaje de PRUEBA a Telegram (verifica token + chat_id)
--chat-id       Detecta tu chat_id: espera mensaje al bot, muestra ID al recibir
--wait N        Segundos de espera para --chat-id (default: 120)
--reseed        Re-seed: marca todo lo publicado como visto SIN alertar (fuentes nuevas)
--no-gemini     Ignora GEMINI_API_KEY y usa solo reglas deterministas
--no-start      Omite mensaje de bienvenida en primer run real
--help          Muestra ayuda
```

### Ejemplos Comunes

```bash
# Primera vez / Testing
python monitor.py --chat-id      # Detecta chat_id (escribe /start al bot)
python monitor.py --test         # Test Telegram
python monitor.py --dry-run      # Simulación completa

# Desarrollo / Debug
python monitor.py --dry-run --no-gemini          # Solo reglas deterministas
STATE_FILE=/tmp/test.json python monitor.py --dry-run  # Estado temporal

# Producción
python monitor.py                 # Ejecución normal (envía, guarda estado)
python monitor.py --reseed        # Marca todo como visto sin alertar (nuevas fuentes)
```

---

## 🏗️ Arquitectura

```
TRABAJO-PRACTICA/
├── monitor.py                  # CLI principal, orquestación, clasificador, Telegram, estado
├── sources.py                  # 12 adaptadores de fuentes (Chile País Minero, LinkedIn, BNE, etc.)
├── config.yaml                 # Config centralizada (interpolación ${VAR:-default})
├── pyproject.toml              # Build (hatch), lint (ruff), type (mypy), test (pytest)
├── .pre-commit-config.yaml     # Hooks: ruff, mypy, basic checks
├── requirements.txt            # Dependencias runtime
├── .env.example                # Variables de entorno ejemplo
├── .gitignore                  # Ignora secrets, venv, build, state
├── config.yaml                 # Config centralizada
├── config.local.yaml.example   # Overrides locales (gitignored)
├── Dockerfile                  # Multi-stage, non-root, healthcheck
├── docker-compose.yml          # Volumen state, resource limits, healthcheck
├── dockerignore                # Ignora archivos en build Docker
├── CHANGELOG.md                # Keep a Changelog format
├── CONTRIBUTING.md             # Guía contribución (nuevas fuentes, classifier, tests)
├── SECURITY.md                 # Política seguridad, reporte vulnerabilidades
├── CODE_OF_CONDUCT.md          # Contributor Covenant 2.1
├── LICENSE                     # MIT
├── tests/                      # Pytest: classifier, sources, dedup, state, config
├── docs/                       # MkDocs Material → documentación
├── .github/workflows/          # CI (lint/test/type), Monitor (cron), Docs, Release
├── .github/ISSUE_TEMPLATE/     # Bug report, feature request, nueva fuente
├── .github/PULL_REQUEST_TEMPLATE.md
├── .github/dependabot.yml      # Updates semanales de dependencias
├── .github/PULL_REQUEST_TEMPLATE.md
├── mkdocs.yml                  # Configuración MkDocs Material
├── docs/                       # MkDocs Material → GitHub Pages
├── .github/workflows/          # CI (lint/test/type/build), Monitor (cron), Docs, Release
├── .github/dependabot.yml      # Updates semanales pip, actions, docker
├── .dockerignore               # Ignora archivos en build Docker
├── assets/                     # Screenshots demo (demo-alert.png, demo-dryrun.png)
├── state/seen.json             # Estado persistente (versionado en Git)
├── .github/workflows/monitor.yml   # Cron 3x/hora + manual dispatch
├── .github/workflows/ci.yml        # Lint, typecheck, test, build
├── .github/workflows/docs.yml      # Deploy MkDocs a GitHub Pages
├── .github/workflows/release.yml   # Build → Test → PyPI → GitHub Release
└── .github/workflows/dependabot.yml # Updates semanales
```

---

## 🤝 Contribuir

¡Las contribuciones son bienvenidas! Especialmente:

- 🔌 **Nuevas fuentes** de empleo (mayor impacto) → [Guía](docs/contributing/new-source.md)
- 🧠 **Mejoras al clasificador** (regex, heurísticas, prompts Gemini) → [Guía](docs/contributing/classifier.md)
- 🧪 **Tests** para fuentes y clasificador → [Guía](docs/contributing/testing.md)
- 📝 **Documentación** y traducciones

```bash
# Setup desarrollo
git clone https://github.com/ch0p11/TRABAJO-PRACTICA.git
cd TRABAJO-PRACTICA
python -m venv .venv && source .venv/bin/activate
pip install -e .[dev]
pre-commit install

# Test + lint + typecheck
pytest tests/ -v
ruff check . && ruff format --check .
mypy .
```

Ver [CONTRIBUTING.md](CONTRIBUTING.md) para detalles completos.

---

## 📄 Licencia

[MIT License](LICENSE) - Libre para uso personal y comercial.

---

## 🙋 Autor

**[@ch0p11](https://github.com/ch0p11)** - Ingeniero Civil de Minas, creado para automatizar mi propia búsqueda de primer trabajo.

---

## ⭐ Star History

[![Star History Chart](https://api.star-history.com/svg?repos=ch0p11/TRABAJO-PRACTICA&type=Date)](https://star-history.com/#ch0p11/TRABAJO-PRACTICA&Date)

---

## 📞 Contacto / Soporte

- **Issues**: [GitHub Issues](https://github.com/ch0p11/TRABAJO-PRACTICA/issues) (bugs, features, nuevas fuentes)
- **Seguridad**: [SECURITY.md](SECURITY.md) (reportar vulnerabilidades privadamente)
- **Email**: ch0p11@users.noreply.github.com