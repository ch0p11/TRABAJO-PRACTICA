# Filtros Personalizados

Cómo adaptar el clasificador a tu perfil específico sin tocar código, usando `config.yaml` y variables de entorno.

---

## 🎯 Casos de Uso Comunes

| Perfil | Qué ajustar |
|--------|-------------|
| **Ingeniero Civil Minas** (default) | Ya configurado |
| **Ingeniero de Ejecución Minas** | `target_careers` + `keywords_include` |
| **Geólogo / Geotécnico** | `target_careers` + `keywords_exclude` (quita exclusiones geología) |
| **Metalúrgico / Procesos** | `target_careers` + `keywords_exclude` |
| **Ambiental / Sustentabilidad Minera** | `target_careers` + `keywords_exclude` |
| **Técnico Universitario Minas** | `experience_max_years`, `keywords_include` |
| **Solo empresas grandes (Codelco, BHP, etc.)** | `keywords_include` con nombres empresas |
| **Solo región específica (Antofagasta, Atacama)** | `keywords_include` con regiones |

---

## ⚙️ Configuración en `config.yaml`

```yaml
# config.local.yaml (gitignored) - tus overrides personales
filters:
  # 1. Palabras que INDICAN trabajo de entrada (se suman a regex internas)
  keywords_include:
    - "ingeniero de ejecucion minas"
    - "tecnico universitario minas"
    - "supervisor junior"
    - "asistente ingenieria"
    - "analista junior"
  
  # 2. Palabras que EXCLUYEN (se suman a regex internas)
  keywords_exclude:
    - "practicante"           # Ya excluido por defecto, pero refuerza
    - "tesis"                 # Memorias/tesis
    - "investigacion"         # Roles de investigación
    - "docente"               # Docencia
    - "vendedor"              # Ventas
    - "mi_palabra_ruido"      # Tu filtro personal
  
  # 3. Carreras objetivo (se suman a MINING_CAREER_RE)
  target_careers:
    - "ingeniería de ejecución en minas"
    - "técnico universitario en minas"
    - "tecnólogo minero"
    - "mi_carrera_especifica"
  
  # 4. Años máximos de experiencia para considerar "entrada"
  experience_max_years: 1  # 0 = default (solo sin experiencia)
```

> **Importante:** Las listas `keywords_include/exclude` y `target_careers` son **aditivas**. Se combinan con las regex hardcodeadas en `monitor.py` (que son muy exhaustivas). Úsalas para términos **muy específicos de tu nicho** que las regex genéricas no cubran.

---

## 🔧 Variables de Entorno Alternativas

Si prefieres no tocar `config.yaml`, usa variables de entorno (`.env` / GitHub Variables):

```bash
# .env
FILTER_KEYWORDS_INCLUDE="ingeniero de ejecucion minas,tecnico universitario minas"
FILTER_KEYWORDS_EXCLUDE="practicante,tesis,investigacion"
FILTER_TARGET_CAREERS="ingeniería de ejecución en minas,técnico universitario en minas"
FILTER_EXPERIENCE_MAX_YEARS=1
```

> El parser actual **no lee estas variables automáticamente**. Para usarlas, añade en `monitor.py`:
> ```python
> # En load_config() o al inicio de process()
> if os.getenv("FILTER_KEYWORDS_INCLUDE"):
>     config["filters"]["keywords_include"].extend(
>         os.getenv("FILTER_KEYWORDS_INCLUDE").split(",")
>     )
> ```

---

## 📝 Ejemplos por Perfil

### 1. Ingeniero de Ejecución en Minas

```yaml
filters:
  keywords_include:
    - "ingeniero de ejecucion"
    - "ejecucion en minas"
    - "ingeniero ejecucion"
  target_careers:
    - "ingeniería de ejecución en minas"
    - "ingeniero de ejecución minas"
    - "ejecución minas"
  experience_max_years: 1
```

### 2. Geólogo / Geotécnico Junior

```yaml
filters:
  keywords_include:
    - "geologo junior"
    - "geotecnico junior"
    - "geologo trainee"
  keywords_exclude:
    # Quita exclusiones que afectan a geología (cuidado: puede aumentar falsos positivos)
    # Mejor: NO uses keywords_exclude para quitar, sino target_careers para incluir
  target_careers:
    - "geologia"
    - "geotecnia"
    - "ingenieria geologica"
  experience_max_years: 2
```

> ⚠️ **Advertencia:** Quitar exclusiones de geología/metalurgia/ambiental **aumentará falsos positivos** (avisos de esas áreas que no son ingeniería). Preferible: mantener exclusiones y agregar tus carreras en `target_careers`.

### 3. Solo Empresas Objetivo (Codelco, BHP, Antofagasta, etc.)

```yaml
filters:
  keywords_include:
    - "codelco"
    - "bhp"
    - "antofagasta minerals"
    - "anglo american"
    - "glencore"
    - "teck"
    - "kinross"
    - "lundin"
    - "collahuasi"
    - "escondida"
    - "pelambres"
    - "centinela"
    - "zaldivar"
    - "spence"
    - "el teniente"
    - "chuquicamata"
    - "radomiro tomic"
```

### 4. Solo Región Específica

```yaml
filters:
  keywords_include:
    - "antofagasta"
    - "calama"
    - "san pedro de atacama"
    - "mejillones"
    - "tocopilla"
    - "atacama"
    - "copiapo"
    - "huasco"
    - "vallenar"
```

---

## 🧪 Testing de Filtros

### Dry-run para validar

```bash
# Ejecuta dry-run y revisa qué pasa filtro vs qué no
python monitor.py --dry-run --no-gemini 2>&1 | grep -E "(MATCH|no tipo)"

# Busca un término específico en logs
python monitor.py --dry-run --no-gemini 2>&1 | grep -i "geologo"
```

### Test unitario de regex

```python
# test_my_filters.py
import re
from monitor import deterministic_decision

# Tu filtro personal
MY_INCLUDE = re.compile(r"ingeniero de ejecucion", re.I)
MY_EXCLUDE = re.compile(r"practicante", re.I)

test_cases = [
    {"title": "Ingeniero de Ejecución Minas", "company": "Codelco", "content": "..."},
    {"title": "Practicante Ingeniería Minas", "company": "BHP", "content": "..."},
]

for case in test_cases:
    decision = deterministic_decision(case)
    print(f"{case['title']}: {'✅' if decision['prefilter'] else '❌'} - {decision['motivo']}")
```

---

## 🔄 Migración desde Regex Hardcodeadas

Si necesitas **cambiar** una regex existente (no solo añadir), tienes dos opciones:

### Opción A: Fork + Modify (recomendado para cambios mayores)

1. Fork el repo
2. Modifica `monitor.py` → regex `ENTRY_RE`, `MINING_CAREER_RE`, etc.
3. Mantén tu fork actualizado con upstream
4. Usa tu fork en GitHub Actions / Docker

### Opción B: Config + Override (para cambios menores)

Las regex hardcodeadas son **muy exhaustivas y probadas**. Antes de modificarlas:

1. **Prueba con `keywords_include/exclude` y `target_careers`**
2. **Ejecuta dry-run** y verifica que no rompes casos existentes
3. **Si es absolutamente necesario**, edita `monitor.py` y documenta por qué en CHANGELOG

---

## 📊 Debugging de Filtros

### Ver qué regex matcheó

```python
# debug_filters.py
from monitor import (
    ENTRY_RE, ENTRY_PROGRAM_STRONG_RE, MINING_CAREER_RE,
    MINING_CONTEXT_RE, NON_MINING_CAREER_RE, NON_ENGINEERING_ROLE_RE,
    NON_MINING_STUDY_RE, fold, simplify_gender, strip_practice_noise
)

text = "Ingeniero de Ejecución en Minas Junior - Codelco"
f = simplify_gender(fold(text))
clean = strip_practice_noise(f)

print(f"Texto original: {text}")
print(f"Folded: {f}")
print(f"Clean: {clean}")
print(f"ENTRY_RE: {bool(ENTRY_RE.search(clean))}")
print(f"ENTRY_PROGRAM_STRONG_RE: {bool(ENTRY_PROGRAM_STRONG_RE.search(clean))}")
print(f"MINING_CAREER_RE: {bool(MINING_CAREER_RE.search(clean))}")
print(f"MINING_CONTEXT_RE: {bool(MINING_CONTEXT_RE.search(f))}")
print(f"NON_MINING_CAREER_RE: {bool(NON_MINING_CAREER_RE.search(f))}")
print(f"NON_ENGINEERING_ROLE_RE: {bool(NON_ENGINEERING_ROLE_RE.search(clean))}")
print(f"NON_MINING_STUDY_RE: {bool(NON_MINING_STUDY_RE.search(clean))}")
```

### Logs de decisión determinista

```bash
# En dry-run, cada item loggea:
· [chiletrabajos:123] MATCH tipo=aprendiz | Ingeniero Junior Mina | aprendiz/trainee/junior para perfil de ingeniería en minas
· [linkedin:456] no tipo=ninguno | Trainee Mantención | aprendiz/trainee/junior no orientado a ingeniería en minas

# El "motivo" te dice QUÉ regla lo aceptó/rechazó
```

---

## 🚀 Próximas Mejoras (Roadmap)

- [ ] **UI Web** para configurar filtros visualmente
- [ ] **Modo "entrenamiento"**: etiqueta manualmente 50 avisos → sugiere regex
- [ ] **Perfiles predefinidos** en config.yaml (`profile: "geologo"`, `profile: "metalurgico"`)
- [ ] **Explicabilidad**: mostrar qué regex específica matcheó en logs
- [ ] **A/B testing**: comparar determinista vs Gemini en mismo dataset

---

## 💡 Tips Pro

1. **Empieza conservador**: `experience_max_years: 0`, pocos `keywords_include`
2. **Itera con dry-run**: `python monitor.py --dry-run --no-gemini` cada cambio
3. **Documenta tus cambios** en `config.local.yaml` con comentarios
4. **Comparte tu config** si crees que sirve a otros → PR a `config.yaml` ejemplo
5. **No quites exclusiones** a menos que sea necesario; añade `target_careers` en su lugar