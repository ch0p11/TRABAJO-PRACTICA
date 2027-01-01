# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Docker support (Dockerfile, docker-compose.yml, .dockerignore)
- Configuration via `config.yaml` (with environment variable interpolation)
- PyPI packaging with `pyproject.toml` (modern Python packaging)
- Pre-commit hooks (Ruff, MyPy, basic checks)
- Type hints foundation and MyPy configuration
- Test structure with pytest
- GitHub Issue and PR templates
- CONTRIBUTING.md, SECURITY.md, CODE_OF_CONDUCT.md
- GitHub Pages documentation workflow
- Badges in README

### Changed
- Split `sources.py` into modular `sources/` package (one file per source)
- Improved README with screenshots section, better structure
- Updated GitHub Actions workflow with lint/test jobs

### Fixed
- Various type annotation improvements

---

## [1.2.0] - 2027-01-01

### Added
- **3 nuevas fuentes**: LinkedIn, FirstJob, Bolsa Nacional de Empleo (BNE)
- **Clasificación opcional con Gemini AI**: confirmación de candidatos y resumen automático
- **Variables de configuración** para límites de detalle por fuente (via GitHub Actions vars)
- **Mensaje de bienvenida** en el primer run real con envío a Telegram
- **Detección automática de TELEGRAM_CHAT_ID** vía `getUpdates`
- **Comando `--reseed`** para marcar avisos como vistos sin alertar
- **Comando `--chat-id`** para descubrir tu chat_id enviando un mensaje al bot
- **Comando `--no-gemini`** para forzar solo reglas deterministas
- **Comando `--no-start`** para omitir mensaje de bienvenida
- **Deduplicación cross-source** por URL canónica y fingerprint título+empresa+ubicación
- **Estado v2** con migración automática desde formato v1 (Chile País Minero)

### Changed
- **Enfoque exclusivo en trabajo de entrada** (aprendiz/trainee/junior/graduado/sin experiencia)
- **Prácticas y memorias desactivadas** (usuario ya encontró práctica desde 2026-12-31)
- **Cron optimizado**: `11,31,51 * * * *` (3x/hora en minutos fuera de punto UTC)
- **Aislamiento de fallos por fuente**: una fuente caída no afecta a las demás
- **Logging mejorado** con timestamps UTC y contadores detallados al final

### Fixed
- Filtro de ubicaciones extranjeras (Australia, Perú, Argentina, etc.)
- Extracción de empresa en Chile País Minero (títulos tipo "Empresa – Título")
- Parsing de fechas relativas ("Hace 2 días", "Hace 3 horas")
- Manejo de BOM UTF-8 en estado JSON (Windows)

---

## [1.1.0] - 2026-12-28

### Added
- **Monitor multi-fuente inicial** (9 fuentes):
  - Chile País Minero (WordPress REST)
  - Portal Minero (API con token embebido)
  - TrabajaEnMineria (agregador JSON + JSON-LD)
  - Chiletrabajos (HTML + JSON-LD)
  - Computrabajo (HTML + JSON-LD)
  - Laborum (API interna)
  - Trabajando.com (Nuxt SSR + API)
  - ConTuTalento (WordPress CPT)
  - Conecta CEIM (WordPress CPT)
- **Clasificador determinista** con regex exhaustivas para:
  - Señales de entrada (aprendiz, trainee, junior, graduado, sin experiencia)
  - Carreras mineras (Ingeniería Civil en Minas, mención minas, etc.)
  - Contexto minero (empresas, faenas, minerales, términos técnicos)
  - Exclusiones (operativos, técnicos, guardias, otras carreras, RRHH, etc.)
- **Deduplicación por fuente** con estado persistente (`state/seen.json`)
- **GitHub Actions workflow** con ejecución programada y manual
- **Telegram Bot** con formato HTML y preview de enlaces
- **Ejecución local** con flags: `--dry-run`, `--test`, `--reseed`

---

## [1.0.0] - 2026-12-26

### Added
- **Monitor inicial** para Chile País Minero (WordPress REST API)
- **Alertas a Telegram** para oportunidades mineras
- **Estado básico** con IDs vistos
- **GitHub Actions** con cron cada 20 minutos
- **README** con instrucciones de configuración

---

## Versioning Policy

- **MAJOR**: Breaking changes to configuration, CLI, or data format
- **MINOR**: New sources, features, significant classifier improvements
- **PATCH**: Bug fixes, regex tweaks, minor config adjustments

## Release Process

1. Update version in `pyproject.toml` and `monitor.py` docstring
2. Update `CHANGELOG.md` with release notes
3. Create Git tag: `git tag v1.2.0`
4. Push tag: `git push origin v1.2.0`
5. GitHub Actions builds and publishes to PyPI (when configured)
6. Create GitHub Release with changelog excerpt