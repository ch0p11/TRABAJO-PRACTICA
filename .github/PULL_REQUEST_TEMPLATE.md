## Descripción

<!-- Explica brevemente qué cambios introduce este PR y por qué -->

## Tipo de cambio

<!-- Marca las que apliquen -->
- [ ] 🐛 Bug fix (cambio que corrige un problema)
- [ ] ✨ Nueva feature (funcionalidad nueva)
- [ ] 🔌 Nueva fuente de empleo
- [ ] ♻️ Refactor (cambio de código que no corrige bug ni agrega feature)
- [ ] 📝 Documentación (README, docstrings, comments, CHANGELOG)
- [ ] 🧪 Tests (agregar/corregir tests)
- [ ] ⚙️ Configuración / CI / Build / Dependencias
- [ ] 🎨 Estilo / Formatting / Lint

## Checklist

<!-- Verifica antes de solicitar review -->

### Código
- [ ] Tests pasan: `pytest tests/ -x`
- [ ] Lint limpio: `ruff check . && ruff format --check .`
- [ ] Type check: `mypy .`
- [ ] Pre-commit pasa: `pre-commit run --all-files`

### Documentación
- [ ] `CHANGELOG.md` actualizado (sección `[Unreleased]`)
- [ ] `README.md` actualizado si cambia CLI, config, fuentes, etc.
- [ ] `config.yaml` actualizado si agrega nuevas opciones
- [ ] Docstrings en funciones/clases nuevas/modificadas

### Si es nueva fuente
- [ ] Archivo en `sources/nuevafuente.py` siguiendo patrón base
- [ ] Registrada en `sources/__init__.py` en `SOURCES`
- [ ] Config en `config.yaml` bajo `sources.nuevafuente`
- [ ] Fila en tabla "Fuentes revisadas" del README
- [ ] Test en `tests/test_sources.py` (mock HTTP)
- [ ] Variables de entorno documentadas en `.env.example`

### Commits
- [ ] Commits atómicos (un cambio lógico por commit)
- [ ] Mensajes convencionales: `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`
- [ ] No commits "wip", "fixup", "typo" en historial final (squash si necesario)

## Testing

<!-- ¿Cómo probaste los cambios? -->

### Local
```bash
# Comandos que ejecutaste y resultado
python monitor.py --dry-run --no-gemini
```

### GitHub Actions
- [ ] Workflow `Monitor Empleabilidad` pasa en fork
- [ ] Workflow `CI` (lint/test) pasa

## Capturas / Logs

<!-- Si aplica, pega output relevante, capturas de Telegram, etc. -->

```
[2027-01-01 12:00:00Z] Fuente NuevaFuente: 5 aviso(s) nuevo(s)
[2027-01-01 12:00:01Z] · [nuevafuente:123] MATCH tipo=aprendiz | Ingeniero Junior Mina | aprendiz/trainee/junior para perfil de ingeniería en minas
```

## Contexto adicional

<!-- Issues relacionados, dependencias, breaking changes, migraciones, etc. -->

Closes #123
Relates to #456