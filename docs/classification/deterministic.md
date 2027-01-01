# Clasificación Determinista

El motor de clasificación principal **no requiere IA**. Usa reglas basadas en regex exhaustivas, probadas y ajustadas para el nicho: **Ingeniería Civil de Minas, nivel entrada, Chile**.

---

## 🎯 Filosofía: "Precisión primero"

> **Mejor perder algunas ofertas reales (falsos negativos) que alertar basura (falsos positivos).**

El usuario recibe ~3-5 alertas/semana relevantes. Un falso positivo rompe la confianza.

---

## 🔄 Pipeline de Decisión

```
┌─────────────────────────────────────────────────────────────┐
│  INPUT: Aviso normalizado (title, company, content, etc.)   │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│  1. PRE-FILTRO: Señales básicas                             │
│     ├── practice_signal: ¿Menciona práctica/memoria?       │
│     ├── entry_signal: ¿Menciona aprendiz/trainee/junior?   │
│     ├── career: ¿Menciona carrera minera explícita?        │
│     ├── mining_context: ¿Contexto minero real?             │
│     └── is_listing: ¿Es aviso de bolsa (vs noticia)?       │
└─────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┴───────────────┐
              ▼                               ▼
         SIN SEÑAL                      TIENE SEÑAL
         ENTRADA/PRÁCTICA                ENTRADA/PRÁCTICA
              │                               │
              ▼                               ▼
         DESCARTAR                    ┌───────────────┐
                                    │ 2. CONTEXTO   │
                                    │    MINERO     │
                                    └───────────────┘
                                             │
                              ┌──────────────┴──────────────┐
                              ▼                             ▼
                         SIN CONTEXTO                   TIENE CONTEXTO
                              │                             │
                              ▼                             ▼
                         DESCARTAR                    ┌───────────────┐
                                                   │ 3. EXCLUSIONES │
                                                   │  (Hard filters)│
                                                   └───────────────┘
                                                              │
                                              ┌───────────────┴───────────────┐
                                              ▼                               ▼
                                         EXCLUIDO                        LIMPIO
                                              │                               │
                                              ▼                               ▼
                                         DESCARTAR                    ┌───────────────┐
                                                                    │ 4. APERTURA   │
                                                                    │  (solo no     │
                                                                    │   listings)   │
                                                                    └───────────────┘
                                                                              │
                                                              ┌───────────────┴───────────────┐
                                                              ▼                               ▼
                                                         NO APERTURA                      TIENE APERTURA
                                                              │                               │
                                                              ▼                               ▼
                                                         DESCARTAR                    ┌───────────────┐
                                                                                      │ 5. PERFIL     │
                                                                                      │  INGENIERÍA   │
                                                                                      └───────────────┘
                                                                                            │
                                              ┌───────────────────────────────────────────┴───────────────────────────────────────────┐
                                              ▼                                                                                       ▼
                                         NO CUMPLE                                                                                   CUMPLE
                                              │                                                                                       │
                                              ▼                                                                                       ▼
                                         DESCARTAR                                                                               ✅ RELEVANTE
                                                                                                                                       (tipo: aprendiz)
```

---

## 📝 Regex Clave (Referencia)

### Señales de Entrada (`ENTRY_RE`, `ENTRY_PROGRAM_STRONG_RE`)

```python
# Fuertes (programas explícitos) - aceptan incluso si el aviso es de otra área técnica
ENTRY_PROGRAM_STRONG_RE = re.compile(
    r"\b(?:"
    r"trainee|trainees|aprendiz|aprendices|aprendizaje\s+profesional"
    r"|programa\s+de\s+(?:graduados?|jovenes\s+profesionales|trainees?|aprendices?)"
    r"|graduate\s+(?:program(?:me)?|trainee|scheme)"
    r"|new\s+graduate\s+program"
    r"|graduate"
    r")\b"
)

# Generales (requieren validación de perfil minero)
ENTRY_RE = re.compile(
    r"\b(?:"
    r"aprendiz|aprendices"
    r"|aprendizaje\s+profesional"
    r"|trainee|trainees"
    r"|programa\s+de\s+(?:graduados?|jovenes\s+profesionales|trainees?|aprendices?)"
    r"|graduados?"
    r"|jovenes\s+profesionales"
    r"|sin\s+experiencia(?:\s+(?:previa|laboral|en\s+mineria))?"
    r"|no\s+requiere\s+experiencia"
    r"|no\s+se\s+(?:necesita|requiere)\s+experiencia"
    r"|experiencia\s+no\s+(?:es\s+)?requerida"
    r"|primer\s+empleo"
    r"|recien\s+(?:egresad|titulad)\w*"
    r"|entry[ -]?level"
    r"|new\s+graduate"
    r"|graduate\s+(?:program(?:me)?|trainee)"
    r"|graduate\s+(?:[a-z]+\s+){0,2}(?:engineer|scientist)"
    r")\b"
)
```

### Carrera Minera Explícita (`MINING_CAREER_RE`)

```python
MINING_CAREER_RE = re.compile(
    r"(?:"
    r"ingenier(?:o|a|os|as|ia)\s+(?:(?:civil(?:es)?\s+)?(?:de\s+|en\s+)?(?:minas|mineria)|"
    r"de\s+ejecucion\s+en\s+(?:minas|mineria)|de\s+ejecucion\s+minera)"
    r"|ing\.?\s*(?:civil\s+)?(?:de\s+|en\s+)?(?:minas|mineria)"
    r"|ingenieria\s+civil\s+(?:en|de)\s+(?:[a-z/]+\s*(?:,\s*|y\s+|o\s+|e\s+)){0,6}(?:minas|mineria)\b"
    r"|mencion\s+(?:en\s+)?(?:minas|mineria)"
    r"|ejecucion\s+en\s+(?:minas|mineria)"
    r"|mining\s+engineer(?:ing)?"
    r")"
)
```

### Contexto Minero Real (`MINING_CONTEXT_RE`)

```python
MINING_CONTEXT_RE = re.compile(
    r"\b(?:mineria|miner[oa]s?|mina|mining|mine|mineral(?:es|s)?|"
    r"faenas?\s+(?:mineras?|de\s+mineria)|cobre|litio|oro|plata|hierro|yodo|salitre|"
    r"relaves?|tailings|rajo|open\s*pit|lixiviacion|leaching|fundicion|smelter|metalurg\w*|"
    r"sernageomin|enami|codelco|collahuasi|escondida|pelambres|centinela|zaldivar|antucoya|teck|"
    r"kinross|anglo\s*american|lundin|sqm|albemarle|capstone|gold\s*fields|cmp|ausenco|"
    r"glencore|altonorte|bhp|amsa|quebrada\s+blanca|mantoverde|caserones|candelaria|salares\s+norte|"
    r"sierra\s+gorda|pucobre|ecometales|orica|enaex|"
    # ... 50+ empresas mineras y términos técnicos
    r")\b"
)
```

> **Nota:** "minas" a secas **NO** cuenta como contexto minero (aparece en listas de carreras). La carrera "ingeniería en minas" se detecta con `MINING_CAREER_RE`.

### Exclusiones Duras (`NON_MINING_CAREER_RE`, `NON_ENGINEERING_ROLE_RE`, `NON_MINING_STUDY_RE`)

```python
# Otras carreras/áreas explícitas en el TÍTULO
NON_MINING_CAREER_RE = re.compile(
    r"\b(?:recursos\s+humanos|contab\w*|finanz\w*|administra\w*|marketing|ventas|juridic\w*|"
    r"psicolog\w*|prevencion\w*|seguridad|ambiental\w*|data\s+analyst|informatic\w*|"
    r"geolog\w*|arquitectur\w*|mecanic\w*|electric\w*|industrial(?:es)?|quimic\w*|"
    r"estructural\w*|automatizacion|telecomunicacion\w*|mecatronic\w*|obras\s+civiles|"
    r"construccion\w*|logistic\w*|compras|bodega\w*|secretari\w*|recepcion\w*|"
    # Roles operativos/servicio
    r"guardia|vigilante|operador|mantenedor|tecnico|muestrero|chofer|ayudante|auxiliar|"
    r"peon|aseador|soldador|albanil|gasfiter|carpintero|contador|administrativ\w*)\b"
)

# Roles que NUNCA son ingeniería, aunque título mencione carrera minera
NON_ENGINEERING_ROLE_RE = re.compile(
    r"(?:"
    r"^\s*tecnic[oa]s?(?:\s*/\s*[ao])?\b|"  # "Técnico en Minas" al inicio
    r"\b(?:guardia|vigilante|operador|mantenedor|muestrero|chofer|ayudante|auxiliar|"
    r"aseador|soldador|albanil|gasfiter|carpintero|secretari\w*|recepcion\w*|contador|administrativ\w*)\b"
    r")"
)

# Carreras de estudio ajenas en CUALQUIER PARTE del texto
NON_MINING_STUDY_RE = re.compile(
    r"\b(?:"
    r"ingenier(?:ia|o|a)\s+(?:(?:civil|industrial|de\s+ejecucion)\s+)?(?:en\s+|de\s+)?"
    r"(?:mecanic[oa]|electric[oa]|industrial|quimic[oa]|informatic[oa]|geologic[oa]|"
    r"ambiental|estructural|automatizacion|telecomunicaciones|mecatronica|"
    r"obras\s+civiles|construccion|geotecni\w*|metalurgic[oa]|hidraulic[oa]|agronom\w*)"
    r"|ingenieria\s+civil\s*[\(,]\s*(?:mecanic|electric|industrial|quimic|metalurg|geotecni|"
    r"ambiental|estructural|hidraul|construccion|informatic|biomedic|transporte|automatiz|"
    r"telecom|mecatron|electromecan|geolog)\w*"
    # ... más patrones
    r")\b"
)
```

---

## 🎓 Prácticas/Memorias (DESACTIVADO)

Desde **2026-12-31** el usuario ya tiene práctica. El monitor **NO alerta** prácticas/memorias.

```python
PRACTICE_STRONG_RE = re.compile(
    r"(?:"
    r"practicas?\s+(?:profesional(?:es)?|pagadas?|de\s+verano|de\s+invierno|y\s+memorias?|20\d\d)"
    r"|(?:programa|convocatoria|proceso)\s+(?:de|a)\s+practicas?"
    r"|practicantes?"
    r"|memoristas?"
    r"|memorias?\s+de\s+titulo"
    r"|memorias?\s+(?:de\s+)?(?:ingenier[oa]s?|ingenieria)"
    r"|practicas?\s+para\s+estudiantes?"
    r")"
)

# Hard rule: aunque Gemini marque relevante, si tipo != "aprendiz" → descarta
if final.get("relevante") and final.get("tipo") != "aprendiz":
    final = {"relevante": False, "tipo": "ninguno", "motivo": "práctica/memoria desactivada"}
```

---

## 🧪 Casos de Prueba (Mental Model)

| Aviso | Título | Empresa | Resultado | Por qué |
|-------|--------|---------|-----------|---------|
| ✅ | "Ingeniero Junior Mina" | Codelco | **RELEVANTE** | Entry signal + carrera explícita + contexto minero |
| ✅ | "Programa Graduados 2027" | BHP | **RELEVANTE** | Strong entry + contexto minero (empresa) |
| ✅ | "Trainee Ingeniería Minas" | Antofagasta Minerals | **RELEVANTE** | Entry + carrera en título |
| ✅ | "Ingeniero de Permisos Junior (Ingeniero Civil en Minas)" | Consultora | **RELEVANTE** | Carrera explícita en título anula exclusión consultora |
| ❌ | "Operador Cargador Frontal" | Minera | **DESCARTADO** | Rol operativo (`NON_ENGINEERING_ROLE_RE`) |
| ❌ | "Trainee Mantención" | Minera | **DESCARTADO** | Área ajena (mantención) sin carrera minera |
| ❌ | "Practicante Ingeniería Civil Minas" | Codelco | **DESCARTADO** | Práctica desactivada |
| ❌ | "Geólogo Junior" | Minera | **DESCARTADO** | Carrera ajena (geología) |
| ❌ | "Analista Datos Junior" | Consultora minera | **DESCARTADO** | Área ajena (datos) sin carrera minera |
| ❌ | "Codelco incorpora 50 nuevos ingenieros" | Noticia | **DESCARTADO** | `NEWS_ONLY_RE` (no es convocatoria) |
| ❌ | "Memorias 2027 Ingeniería Minas" | Universidad | **DESCARTADO** | Práctica/memoria desactivada |
| ❌ | "Guardia Seguridad (Ingeniero Minas)" | Empresa | **DESCARTADO** | `NON_ENGINEERING_ROLE_RE` (guardia) |

---

## ⚙️ Personalización via `config.yaml`

```yaml
filters:
  # Extiende (no reemplaza) las regex internas
  keywords_include:
    - "mi_palabra_entrada"
  keywords_exclude:
    - "mi_palabra_excluir"
  
  target_careers:
    - "mi_carrera_objetivo"
  
  experience_max_years: 0  # Solo 0 años experiencia
```

> Las listas `keywords_include/exclude` son **adicionales** a las regex hardcodeadas. Úsalas para términos muy específicos de tu nicho.

---

## 🤖 Gemini AI (Capa Opcional)

Si `GEMINI_API_KEY` está configurada y no usas `--no-gemini`:

1. **Prefiltro determinista** pasa → candidato a Gemini
2. **Gemini evalúa** con prompt especializado (ver `GEMINI_PROMPT` en `monitor.py`)
3. **Gemini decide** `relevante: true/false` + `resumen` + `motivo`
4. **Hard rule**: Si Gemini dice `tipo != "aprendiz"` → descarta (prácticas desactivadas)
5. **Fallback**: Si Gemini falla (rate limit, error, timeout) → usa decisión determinista

**Ventajas Gemini:**
- Entiende contexto semántico ("trainee de mantenimiento" vs "trainee ingeniería")
- Genera resúmenes útiles de 2 frases
- Detecta matices que regex no capturan

**Desventajas:**
- Latencia (~1-3s por candidato)
- Costo (gratis en AI Studio tier, pero limitado)
- Ocasional hallucination / falsos positivos

**Recomendación:** Úsalo como **confirmación**, no como filtro principal. El determinista ya es muy preciso.

---

## 📊 Métricas de Calidad (Internas)

El monitor loggea cada decisión:

```
· [chiletrabajos:12345] MATCH tipo=aprendiz | Ingeniero Junior Mina | aprendiz/trainee/junior para perfil de ingeniería en minas
· [linkedin:67890] no tipo=ninguno | Trainee Mantención | aprendiz/trainee/junior no orientado a ingeniería en minas
· [computrabajo:abcde] no tipo=ninguno | Practicante Ingeniería Minas | práctica/memoria desactivada: solo aprendiz/trainee/junior
```

**Para analizar:**
```bash
# Tasa de acierto aproximada (dry-run)
python monitor.py --dry-run --no-gemini 2>&1 | grep -c "MATCH"
python monitor.py --dry-run --no-gemini 2>&1 | grep -c "no tipo=ninguno"
```