# Clasificación con Gemini AI

Capa opcional de IA que **confirma** candidatos del prefiltrado determinista y genera **resúmenes útiles**.

---

## 🎯 Por qué Gemini (y no solo regex)

| Determinista | Gemini |
|--------------|--------|
| 100% reproducible | Entiende semántica/contexto |
| Cero costo / latencia | ~1-3s por candidato |
| Reglas explícitas | Detecta matices ("trainee de mantenimiento" vs "trainee ingeniería") |
| **No genera resúmenes** | **Genera resumen de 2 frases** |
| Precisión ~95% | Recall ~98% (atrapa casos edge) |

**Arquitectura híbrida:** Determinista = filtro principal (rápido, barato, explicable). Gemini = confirmación + enriquecimiento (solo candidatos que pasan prefiltrado).

---

## ⚙️ Configuración

### Variables de entorno

```bash
# .env / GitHub Secrets
GEMINI_API_KEY=AIzaSyC...           # Obligatorio para habilitar
GEMINI_MODEL=gemini-2.5-flash      # Opcional (default)
```

### Modelos soportados

| Modelo | Velocidad | Calidad | Costo (AI Studio free tier) |
|--------|-----------|---------|----------------------------|
| `gemini-2.5-flash` | ⚡⚡⚡ Rápido | ✅✅ Bueno | Gratis (1.500 req/día) |
| `gemini-2.5-pro` | ⚡⚡ Medio | ✅✅✅ Mejor | Gratis (limitado) |
| `gemini-1.5-flash` | ⚡⚡⚡ Rápido | ✅✅ Bueno | Gratis |
| `gemini-1.5-pro` | ⚡ Lento | ✅✅✅ Mejor | Gratis (limitado) |

> **Recomendación:** `gemini-2.5-flash` (default) - mejor balance velocidad/calidad para clasificación binaria.

### Desactivar temporalmente

```bash
# CLI
python monitor.py --no-gemini

# GitHub Actions: no definir GEMINI_API_KEY secret
# O definir variable GEMINI_API_KEY="" (vacía)
```

---

## 🔄 Flujo de Ejecución

```
┌────────────────────────────────────────────────────────────┐
│  Candidato pasa prefiltrado determinista (prefilter=True)  │
└────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌────────────────────────────────────────────────────────────┐
│  ¿GEMINI_API_KEY definida y no --no-gemini?                │
└────────────────────────────────────────────────────────────┘
              │                              │
             SÍ                               NO
              │                              │
              ▼                              ▼
┌─────────────────────────┐    ┌─────────────────────────────┐
│  Llamar Gemini API      │    │  Usar decisión determinista │
│  - Prompt especializado │    │  - Resumen = excerpt[:400]  │
│  - Temp=0, JSON output  │    │  - Motivo = motivo det.     │
│  - Timeout 30s          │    │                             │
└─────────────────────────┘    └─────────────────────────────┘
              │                              │
              ▼                              ▼
┌────────────────────────────────────────────────────────────┐
│  ¿Gemini respondió OK y JSON parseable?                    │
└────────────────────────────────────────────────────────────┘
              │                              │
             SÍ                               NO (error/429/parse)
              │                              │
              ▼                              ▼
┌─────────────────────────┐    ┌─────────────────────────────┐
│  Validar respuesta:     │    │  Log: "Gemini falló... uso  │
│  - relevante: bool      │    │  reglas deterministas"      │
│  - tipo: "aprendiz"     │    │  Usa decisión determinista  │
│    | "ninguno"          │    │                             │
│  - resumen: str (≤600)  │    │                             │
│  - motivo: str (≤300)   │    │                             │
└─────────────────────────┘    └─────────────────────────────┘
              │                              │
              ▼                              ▼
┌────────────────────────────────────────────────────────────┐
│  HARD RULE: Si tipo != "aprendiz" → descarta (prácticas    │
│  desactivadas). Incluso si Gemini dice relevante=true.     │
└────────────────────────────────────────────────────────────┘
```

---

## 📝 Prompt Completo (Referencia)

```python
GEMINI_PROMPT = """Eres un filtro de TRABAJO JUNIOR para un egresado de Ingeniería Civil en Minas / Ingeniero de Minas en Chile.
Recibirás una publicación de empleabilidad de un medio minero o un aviso de una bolsa de trabajo/portal de empleo.

NO BUSCAMOS PRÁCTICAS NI MEMORIAS: el usuario ya encontró práctica. Cualquier aviso de práctica
profesional, practicante, memoria de título o internship debe marcarse relevante=false (tipo "ninguno"),
aunque sea de Ingeniería en Minas.

REGLA DE ORO: el usuario quiere su PRIMER TRABAJO en CUALQUIER ÁREA de la minería, en un puesto de
INGENIERÍA (idealmente Ingeniería Civil en Minas). No bastan "minería", "aprendiz" o "sin experiencia":
el aviso debe ser un puesto o programa de ENTRADA para un perfil de ingeniería.

Único tipo relevante: "aprendiz": puesto inicial aprendiz, trainee, junior, programa de graduados /
graduate program, jóvenes profesionales, primer empleo o "sin experiencia", orientado a ingeniería
(idealmente Ingeniería en Minas) en una empresa minera, de ingeniería/minería o proveedora del sector.
Un programa genérico de aprendices de planta, operadores o técnicos NO cuenta.

Marca relevante=false si:
- Es práctica profesional, memoria, practicante, memorista o internship (búsqueda desactivada).
- El puesto es operativo, técnico, de servicio u oficio, aunque mencione minería o "sin experiencia":
  guardia/vigilante/seguridad, operador, mantenedor/mecánico, técnico, muestreador, chofer/conductor,
  ayudante/auxiliar/peon, aseo, soldador, albañil, gasfiter, carpintero, bodeguero, etc.
- Es un puesto de otra carrera/área (recursos humanos, formación/capacitación, marketing, ventas,
  comunicaciones, contabilidad/finanzas, administración, logística/compras, prevención de riesgos,
  geología, metalurgia, ambiente, datos/analítica/software, derecho, psicología, etc.) o de otra
  ingeniería (mecánica, eléctrica, electrónica, industrial, química, civil obras, estructural, hidráulica,
  geotecnia, automatización, telecomunicaciones...), SALVO que el aviso incluya también explícitamente
  la carrera de Ingeniería (Civil) en Minas.
- Es una consultora/empresa genérica que lista "ingeniería civil (industrial, minas, mecánica...)" sin
  contexto minero propio: la palabra "minas" en una lista de carreras no basta si el aviso no es de minería.
- Es una noticia sobre personas que YA ingresaron o fueron seleccionadas, en vez de una convocatoria abierta.
- Es una guía, artículo, ranking, resumen de noticias, o una oferta para profesionales con experiencia
  o jefaturas/supervisión.
- No hay información suficiente de que sea una oportunidad abierta y atingente al perfil.

Responde SOLO un objeto JSON válido, sin markdown, con esta forma:
{"relevante": true|false, "tipo": "aprendiz"|"ninguno",
 "resumen": "máximo 2 frases en español: empresa, programa/cargo, requisito clave y plazo si aparece",
 "motivo": "breve justificación"}
Si relevant=false, usa tipo "ninguno" y resumen ""."""
```

---

## 📤 Input a Gemini (por candidato)

```python
user_msg = (
    f"Fuente: {post.get('source_name', '')}\n"
    f"Empresa: {post.get('company', '')}\n"
    f"Ubicación: {post.get('location', '')}\n"
    f"Título: {post['title']}\n"
    f"Fecha de publicación: {post.get('date_local', '')}\n"
    f"Enlace: {post.get('link', '')}\n"
    f"Texto: {post['text'][:8000]}"  # Truncado a 8k chars
)
```

**Config API:**
- `temperature=0` (determinista)
- `response_mime_type="application/json"` (output JSON nativo)
- `system_instruction=GEMINI_PROMPT`

---

## 📥 Output Esperado

```json
{
  "relevante": true,
  "tipo": "aprendiz",
  "resumen": "Codelco abre programa de graduados 2027 para ingenieros civiles de minas. Requiere título reciente y disponibilidad para turnos en Chuquicamata. Postulación hasta 15/02/2027.",
  "motivo": "Programa de graduados explícito para ingeniería civil en minas en empresa minera major."
}
```

```json
{
  "relevante": false,
  "tipo": "ninguno",
  "resumen": "",
  "motivo": "Aviso de práctica profesional, no trabajo de entrada (búsqueda desactivada)."
}
```

---

## 🛡️ Validación y Fallbacks

```python
def _parse_json_object(raw: str) -> Optional[Dict]:
    # 1. Strip markdown fences
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.S | re.I).strip()
    # 2. Try direct parse
    try: return json.loads(raw)
    except: pass
    # 3. Extract first {...} block
    i, j = raw.find("{"), raw.rfind("}")
    if i != -1 and j > i:
        try: return json.loads(raw[i:j+1])
        except: pass
    return None
```

**Fallas manejadas:**
- Respuesta vacía / truncada
- Markdown fences (```json ... ```)
- JSON inválido / campos faltantes
- `tipo` no en `["aprendiz", "ninguno"]` → normaliza a `"ninguno"`
- `relevant=true` pero `tipo="ninguno"` → fuerza `relevant=false`

---

## 💰 Costos y Límites

### Google AI Studio Free Tier (2024-2025)

| Límite | Valor |
|--------|-------|
| Requests/min | 60 |
| Requests/día | 1,500 |
| Tokens/min | 1,000,000 |
| Modelos | 2.5-flash, 2.5-pro, 1.5-flash, 1.5-pro |

### Estimación de uso del monitor

| Métrica | Valor |
|---------|-------|
| Candidatos/corrida | ~20-50 (pasan prefiltrado) |
| Corridas/día | 72 (3x/hora) |
| Requests/día | ~1,500-3,500 |
| **¿Cabe en free tier?** | **Límite** (1,500 req/día) |

> **⚠️ Importante:** Con 12 fuentes × 3x/hora, podrías exceder el límite diario gratuito si muchas ofertas pasan el prefiltrado.

### Mitigación

```bash
# 1. Reduce candidatos (config.yaml / GitHub Variables)
LINKEDIN_MAX_DETAILS=4
CHILETRABAJOS_MAX_DETAILS=4
COMPUTRABAJO_MAX_DETAILS=4

# 2. Usa modelo más barato (flash ya es el más barato)
GEMINI_MODEL=gemini-2.5-flash

# 3. Desactiva si no necesitas resúmenes IA
# No definir GEMINI_API_KEY
```

---

## 🐛 Troubleshooting Gemini

| Error | Causa | Solución |
|-------|-------|----------|
| `Gemini no disponible (import)` | `google-genai` no instalado | `pip install google-genai>=1.0` |
| `Gemini falló (429)` | Rate limit excedido | Espera, reduce `*_MAX_DETAILS`, o usa `--no-gemini` |
| `Gemini falló (400)` | API key inválida / modelo no existe | Verifica `GEMINI_API_KEY` y `GEMINI_MODEL` |
| `Gemini devolvió respuesta no parseable` | Output no JSON / truncado | Reintenta (fallback a determinista) |
| `Gemini falló (timeout)` | Request > 30s | Reduce `text[:8000]` o usa modelo más rápido |

**Logs típicos:**
```
[2027-01-01 12:00:05Z] · [linkedin:123] MATCH tipo=aprendiz | Junior Mining Engineer | aprendiz/trainee/junior para perfil de ingeniería en minas
[2027-01-01 12:00:08Z] Gemini falló (429: Resource exhausted); uso reglas deterministas
[2027-01-01 12:00:08Z] · [linkedin:456] no tipo=ninguno | Trainee Maintenance | aprendiz/trainee/junior no orientado a ingeniería en minas
```

---

## 🔮 Futuro: Prompt Engineering Avanzado

Ideas para mejorar (PRs welcome):

1. **Few-shot examples** en prompt (5-10 casos etiquetados)
2. **Chain-of-thought** para razonamiento explícito antes de decidir
3. **Structured output** con `response_schema` (Pydantic-style)
4. **Batch classification** (múltiples candidatos en 1 request)
5. **Fine-tuning** en dataset propio (cuando haya suficiente data)

---

## 📚 Recursos

- [Google AI Studio](https://aistudio.google.com/) - Obtén API key gratis
- [Gemini API Docs](https://ai.google.dev/docs) - Referencia completa
- [google-genai PyPI](https://pypi.org/project/google-genai/) - Cliente Python oficial
- [Prompt Engineering Guide](https://cloud.google.com/vertex-ai/generative-ai/docs/learn/prompts) - Mejores prácticas