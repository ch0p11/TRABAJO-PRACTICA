# Política de Seguridad

## Versiones Soportadas

| Versión | Soportada |
|---------|-----------|
| 1.2.x   | ✅ Sí     |
| 1.1.x   | ❌ No     |
| 1.0.x   | ❌ No     |

Solo la versión mayor más reciente recibe parches de seguridad.

---

## Reportar una Vulnerabilidad

**NO abras un issue público** para vulnerabilidades de seguridad.

En su lugar, reporta privadamente:

1. **Email**: security@ch0p11.dev (o via GitHub Security Advisories)
2. **GitHub Security Advisory**: https://github.com/ch0p11/TRABAJO-PRACTICA/security/advisories/new

Incluye en el reporte:
- Descripción de la vulnerabilidad
- Pasos para reproducir
- Impacto potencial
- Versión(es) afectada(s)
- Cualquier PoC o exploit conocido

---

## Tiempo de Respuesta

| Severidad | Respuesta Inicial | Parche Estimado |
|-----------|-------------------|-----------------|
| Crítica   | ≤ 48 horas        | ≤ 7 días        |
| Alta      | ≤ 72 horas        | ≤ 14 días       |
| Media     | ≤ 5 días          | ≤ 30 días       |
| Baja      | ≤ 10 días         | Próximo release |

Te mantendremos informado del progreso.

---

## Divulgación Responsable

- Coordinaremos la divulgación pública **después** de que el parche esté disponible
- Reconoceremos tu contribución en el advisory (si lo deseas)
- Pedimos que no publiques detalles técnicos antes del parche

---

## Secretos y Credenciales

Este monitor maneja secretos sensibles:

| Secreto | Uso | Rotación |
|---------|-----|----------|
| `TELEGRAM_BOT_TOKEN` | Enviar alertas a Telegram | Inmediata si se filtra (usa `/revoke` en @BotFather) |
| `TELEGRAM_CHAT_ID` | Destinatario de alertas | Baja prioridad (no es secreto per se) |
| `GEMINI_API_KEY` | Clasificación IA opcional | Rotar en Google AI Studio si se filtra |

### Buenas prácticas

1. **Nunca** commitees secretos al repo (`.gitignore` incluye `.env`)
2. Usa **GitHub Secrets** para Actions (Settings → Secrets and variables → Actions)
3. Usa **Variables de Actions** para config no secreta (GEMINI_MODEL, límites de detalle)
4. Si un token se filtra accidentalmente:
   - Revócalo **inmediatamente** en el proveedor (@BotFather, Google AI Studio)
   - Actualiza el secreto en GitHub
   - Rota cualquier otro secreto que pudiera haberse expuesto junto

---

## Superficie de Ataque

### Código propio
- `monitor.py`: CLI, clasificador, Telegram, estado
- `sources/`: 12 adaptadores HTTP a sitios públicos
- Sin servidor web, sin base de datos, sin input de usuarios no confiables

### Dependencias (auditadas en CI)
```bash
pip-audit  # o: pip install pip-audit && pip-audit
```

Principales:
- `requests` - HTTP client (bien mantenido)
- `beautifulsoup4` - HTML parsing (bien mantenido)
- `google-genai` - Cliente oficial Google (nuevo, vigilar actualizaciones)

### Datos externos (no confiables)
- HTML/JSON de 12 portales de empleo públicos
- Sanitización: `clean_html()` strip tags, `fold()` normaliza Unicode
- Validación: `make_item()` estructura fija, tipos conocidos
- Timeouts: 20-35s por request, reintentos limitados

---

## Hardening en Despliegue

### GitHub Actions (recomendado)
- Permisos mínimos: `contents: write` solo para committear `state/seen.json`
- Secrets inyectados como env vars (no en logs)
- `concurrency` evita ejecuciones paralelas que corrompan estado

### Docker / VPS
```yaml
# docker-compose.yml
user: "1000:1000"  # non-root
read_only: true    # filesystem de solo lectura
tmpfs:
  - /tmp
  - /app/state     # solo directorio de estado escribible
cap_drop:
  - ALL
security_opt:
  - no-new-privileges:true
```

### Variables de entorno sensibles
```bash
# .env (NUNCA en repo)
TELEGRAM_BOT_TOKEN=123456:ABC-DEF...
TELEGRAM_CHAT_ID=-1001234567890
GEMINI_API_KEY=AIzaSy...
```

---

## Historial de Seguridad

| Fecha | Versión | CVE/Descripción | Acción |
|-------|---------|-----------------|--------|
| 2027-01-01 | 1.2.0 | Política inicial | Documentada |

---

## Contacto Seguridad

- **Email**: security@ch0p11.dev
- **GPG**: Disponible bajo petición
- **GitHub Security Advisories**: Para reportes coordinados

---

*Esta política se inspira en las mejores prácticas de [GitHub Security](https://docs.github.com/en/code-security/getting-started/github-security-features) y [OpenSSF](https://openssf.org/).*