# CLAUDE.md — Analizador de Tickets Liverpool

Proyecto web en Python que procesa un Excel con tickets de incidentes de TI de Liverpool,
evalúa la calidad de la documentación con IA y genera reportes con la puntuación de cada ticket.

---

## Stack

- **Backend:** Python + Flask
- **Lectura/escritura Excel:** pandas + openpyxl
- **Agente IA:** `gemini-2.0-flash` vía `google-genai` (⚠️ modelo pendiente de confirmar — ver Pendientes);
  motor del evaluador intercambiable con modelo local vía **Ollama** (`EVALUATOR_BACKEND`)
- **Validación de outputs IA:** pydantic + structured outputs
- **Procesamiento asíncrono:** lotes concurrentes con workers (`concurrent.futures`)
- **Gráficas / dashboards:** Plotly
- **Estado de sesión:** Cloud Storage (DataFrame procesado como `.parquet` por ID de sesión)
- **Plataforma:** GCP (Cloud Run + Vertex AI + Cloud Storage)

---

## Comandos de desarrollo

```powershell
.venv\Scripts\activate                     # entorno virtual
python run.py                              # servidor en http://127.0.0.1:5000
python -m pytest -q                        # tests
python scripts/calibrar_aw.py --motor ollama --modelo qwen3:30b-a3b   # calibración local vs etiquetas manuales
python scripts/calibrar_aw.py data/evaluacionAWmanual_anon.ods --contexto data/calibracion/contexto_anon.parquet --motor gemini --modelo gemini-3.5-flash-lite --lote 10   # con Gemini (datos anonimizados)
tools\tailwindcss.exe -c tailwind.config.js -i app/static/css/input.css -o app/static/css/output.css --minify
```

- `tools/tailwindcss.exe` es el ejecutable standalone de Tailwind v3.4.17 (no está en git). Recompilar el CSS tras cambiar clases en templates o JS (agregar `--watch` mientras se trabaja en la UI).
- Sin `GCP_PROJECT` ni `GEMINI_API_KEY` en `.env` la app corre en **modo sin IA**: solo puntúan los Tiers (máx. 57) y la UI muestra un aviso.
- Motor del evaluador: `EVALUATOR_BACKEND=gemini|ollama|stub` (vacío = automático). Mismo prompt y schema en ambos;
  el chat siempre usa Gemini. Con Ollama en CPU usar `BATCH_SIZE=5` y `MAX_WORKERS=1`. Ver `.env.example`.
- `SECRET_KEY` vacía en `.env`: en local se usa una de desarrollo; en Cloud Run hay que definirla (si falta, la app falla a propósito).
- En local, las sesiones se guardan en `data/sessions/<session_id>/` (excluido de git).

---

## Archivo Excel de entrada

- ~66,652 registros, una sola hoja, 55 columnas (A–BC)
- Carga manual: el usuario sube el archivo original completo a la app
- Las columnas se leen **por nombre de encabezado**, no por índice numérico
- pandas filtra internamente solo las columnas relevantes — el usuario no prepara el archivo

### Columnas relevantes

| Letra | Encabezado exacto           | Descripción                                            |
|-------|-----------------------------|--------------------------------------------------------|
| L     | IncidentNumber              | Identificador único del ticket                         |
| O     | Summary                     | Descripción breve del incidente (⚠️ uso por definir)    |
| H     | PRIORIDAD                   | Prioridad (01-CRITICO a 04-BAJO)                       |
| V     | Priority                    | Prioridad en texto                                     |
| AF    | CategorizationTier1         | Tipo de falla al abrir (ej: FALLA / ERROR)             |
| AG    | CategorizationTier2         | Cómo se manifestó (ej: LENTITUD, ACCESO)               |
| AH    | CategorizationTier3         | Dónde ocurrió (ej: DISPOSITIVO, APLICACION)            |
| AM    | ResolutionCategoryTier1     | Tipo de resolución — qué se hizo ✅ VALORES REALES     |
| AN    | ResolutionCategoryTier2     | Cómo se resolvió ✅ VALORES REALES                     |
| AO    | ResolutionCategoryTier3     | En qué elemento se resolvió ✅ VALORES REALES          |
| AP    | ClosureProductCategoryTier1 | Familia del producto al cerrar (ej: HARDWARE)          |
| AQ    | ClosureProductCategoryTier2 | Tipo del producto al cerrar (ej: PERIFERICO)           |
| AR    | ClosureProductCategoryTier3 | Modelo/tipo del equipo — CI definitivo del ticket      |
| AW    | RESOLUCION                  | ⭐ Nota de solución en texto libre — COLUMNA PRINCIPAL  |

### Columnas para dashboards y chat (no participan en el scoring)

| Encabezado exacto            | Uso                                            |
|------------------------------|------------------------------------------------|
| AssignedSupportOrganization  | Organización técnica asignada (ej: TI-SOPORTE) |
| AssignedGroup                | Grupo técnico asignado (ej: ATS LIV)           |
| LastResolvedDate             | Fecha de cierre/resolución — gráfica 9 (evolución temporal) |
| Status                       | Estado del ticket (Cerrado, Cancelado, Asignado, ...) |

### Columnas DESCARTADAS

| Letra | Encabezado                 | Razón                                                                        |
|-------|----------------------------|------------------------------------------------------------------------------|
| AL    | CA1                        | ⚠️ FÓRMULA: `=CONCATENATE(AF,AG,AH,AI,AJ,AK)` — sin valor real              |
| AS    | FAiL1                      | ⚠️ FÓRMULA: `=CONCATENATE(AM,AN,AO,AP,AQ,AR)` — sin valor real              |
| AI    | ProductCategorizationTier1 | ~90.8% similar a AP; ~6,100 discrepancias — se usa AP como fuente            |
| AJ    | ProductCategorizationTier2 | ~89.4% similar a AQ; ~7,100 discrepancias — se usa AQ como fuente            |
| AK    | ProductCategorizationTier3 | ~82.9% similar a AR; ~11,379 discrepancias (AK tiene modelo, AR=SIN DATOS) — se usa AR |
| AT    | ClosureProductName         | Vacía en casi la totalidad del dataset                                       |
| AU    | ClosureManufacturer        | Vacía en casi la totalidad del dataset                                       |
| AV    | ClosureProductModelVersion | Vacía en la totalidad del dataset                                            |
| AX–BC | —                          | Datos org/empresa — fuera del scope del scoring (excepto las de dashboards)  |

### Nota sobre AI/AJ/AK vs AP/AQ/AR

Verificación realizada sobre 66,652 tickets: AI/AJ/AK y AP/AQ/AR **no son idénticas**.
Los porcentajes de coincidencia son ~82.9–90.8%, con ~11,379 diferencias en AK vs AR
(casos donde AK tiene modelo del dispositivo pero AR contiene `SIN DATOS`).

**Decisión de scoring:** se trabaja únicamente con AP/AQ/AR (CI definitivo al cierre).
Las columnas AI, AJ, AK se descartan y **no se usan como fallback**. El ~48% de tickets sin
AP/AQ/AR válidos no recibe puntos de Dispositivo por esas fuentes — el agente puede
compensar (5 pts) si AW menciona el CI.

---

## Cobertura de datos (verificada sobre 66,652 tickets)

### Campo RESOLUCION (AW)

- **63,215 tickets** con AW válido (95%); con la regla de Status solo van a la IA los **63,147** cerrados/resueltos con AW válido
  (cifras del 09/12/2026, ya con los 223 tickets que empiezan con `===`)
- Muy repetidos: solo **28,089 textos distintos**; 19,792 (31%) dicen exactamente "Ticket resuelto automaticamente"
- **3,437 tickets** con AW vacío/inválido (5%) — 0 en AW automático, sin llamar a Gemini

### Cobertura por columna

| Columna                          | Con contenido válido | Vacíos / SIN DATOS |
|----------------------------------|----------------------|--------------------|
| AW (RESOLUCION)                  | 63,215 tickets (95%) | 3,437 tickets (5%) |
| AF (CategorizationTier1)         | ~98%                 | ~2%                |
| AG (CategorizationTier2)         | ~53%                 | ~47%               |
| AH (CategorizationTier3)         | ~53%                 | ~47%               |
| AM (ResolutionCategoryTier1)     | ~39%                 | ~61%               |
| AN (ResolutionCategoryTier2)     | ~39%                 | ~61%               |
| AO (ResolutionCategoryTier3)     | ~39%                 | ~61%               |
| AP (ClosureProductCategoryTier1) | ~52%                 | ~48%               |
| AQ (ClosureProductCategoryTier2) | ~52%                 | ~48%               |
| AR (ClosureProductCategoryTier3) | ~52%                 | ~48%               |

> **Implicación importante:** el contexto Tier que se pasa al agente estará vacío en 47–61%
> de los tickets. El prompt del agente debe indicar explícitamente que **la ausencia de
> contexto Tier no debe penalizar la evaluación de AW**.

### Análisis del 61% sin triada AM/AN/AO (verificado)

Del 60.8% de tickets sin ResolutionCategoryTier (40,503 tickets):

| Organización (AssignedSupportOrganization) | Tickets sin triada | % del total vacío |
|--------------------------------------------|--------------------|-------------------|
| TI-SOPORTE                                 | 32,732             | 80.8%             |
| TI - PVD                                   | 3,327              | 8.2%              |
| TI-INGENIERIA SOFTWARE                     | 2,805              | 6.9%              |
| Resto de organizaciones                    | 1,639              | ~4%               |

| Grupo técnico (AssignedGroup) | Tickets sin triada | % del total vacío |
|-------------------------------|--------------------|-------------------|
| ATS LIV                       | 24,650             | 60.9%             |
| PVD - TOSHIBA HWDT            | 3,311              | 8.2%              |
| ATS LOGISTICA                 | 3,134              | 7.7%              |
| AMS XD APPSURTIDO             | 1,832              | 4.5%              |

**Conclusión:** el problema es altamente concentrado — TI-SOPORTE acumula el 80.8% y su grupo
ATS LIV el 60.9% de todos los tickets sin triada de resolución. No es un problema distribuido
sino un patrón de comportamiento de un grupo específico que sistemáticamente no llena esos campos.

> **Nota:** la columna `Department_1` está vacía en 87.5% de los tickets sin triada — no es útil
> para este análisis. Usar `AssignedSupportOrganization` y `AssignedGroup` como referencia.

---

## Valores inválidos en columnas Tier

Los siguientes valores se tratan como **dato faltante** en AP, AQ, AR, AM, AN, AO, AF, AG, AH:

- `SIN DATOS`
- `IMOD`
- `PENDIENTE`
- vacío / `None`
- cadena que empiece con `=` (fórmula sin evaluar)

La comparación ignora mayúsculas y espacios sobrantes: `sin datos`, ` SIN DATOS ` y `SIN  DATOS`
(doble espacio — 167 casos en AR del archivo real) son inválidos.

**AW con separador `===`:** en AW (no en Tiers) dos o más `=` al inicio son una línea separadora de plantilla
(`===\nHola ! Te comparto…`, 223 tickets cerrados en el archivo real): se ignoran y se evalúa el resto.
Un solo `=` sigue siendo fórmula → inválido. Los Excels generados escriben como texto toda celda que empiece
con `=` (`excel_writer.as_literal_text`).

---

## Lógica de scoring (0–100 puntos por ticket)

```text
score_total = score_dispositivo + score_sintoma + score_solucion
```

### Solo se califican tickets Cerrado o Resuelto

Solo los tickets con `Status` **Cerrado** o **Resuelto** (comparación sin mayúsculas/espacios)
tienen la solución documentada y reciben score (columna interna `evaluable`). El resto
(Asignado, Pendiente, En curso, Cancelado) **no se califica ni va a Gemini**: scores vacíos
(fuera de todo promedio) y justificación `"No evaluado: ticket en estado <Status>."`.

Verificado en el archivo de 66,652: 63,311 evaluables (63,263 Cerrado + 48 Resuelto) y 3,341 no
cerrados. El 92% del AW vacío venía de tickets no cerrados; entre los cerrados el AW vacío es ~0.6%.

### Dispositivo — 20 pts (4 fuentes independientes de 5 pts c/u)

Cada fuente se evalúa por separado; una fuente inválida no anula las demás.

| Fuente | Columna | Criterio                                                | Puntos | Quién evalúa |
|--------|---------|---------------------------------------------------------|--------|--------------|
| 1      | AP      | Valor válido (no inválido)                              | 5 pts  | Python       |
| 2      | AQ      | Valor válido (no inválido)                              | 5 pts  | Python       |
| 3      | AR      | Valor válido (no inválido)                              | 5 pts  | Python       |
| 4      | AW      | El agente detecta mención del dispositivo/CI en la nota | 5 pts  | Gemini       |

### Síntoma — 30 pts (4 fuentes independientes: 3 × 5 pts + 15 pts)

Misma lógica que Dispositivo: cada fuente se evalúa por separado.

| Fuente | Columna | Criterio                                                         | Puntos | Quién evalúa |
|--------|---------|------------------------------------------------------------------|--------|--------------|
| 1      | AF      | Valor válido (no inválido)                                       | 5 pts  | Python       |
| 2      | AG      | Valor válido (no inválido)                                       | 5 pts  | Python       |
| 3      | AH      | Valor válido (no inválido)                                       | 5 pts  | Python       |
| 4      | AW      | El agente detecta descripción técnica de los signos de la falla  | 15 pts | Gemini       |

- Criterio de AW: *"Indicar y describir de manera técnica los principales signos de las fallas reportadas"*
- Para Gemini, AF/AG/AH siguen siendo solo contexto: la fuente 4 se decide únicamente por el texto de AW

### Solución — 50 pts (4 fuentes independientes: 3 × 9 pts + 23 pts)

| Fuente | Columna | Criterio                                                         | Puntos | Quién evalúa |
|--------|---------|------------------------------------------------------------------|--------|--------------|
| 1      | AM      | Valor válido (no inválido)                                       | 9 pts  | Python       |
| 2      | AN      | Valor válido (no inválido)                                       | 9 pts  | Python       |
| 3      | AO      | Valor válido (no inválido)                                       | 9 pts  | Python       |
| 4      | AW      | El agente detecta la acción específica de recuperación           | 23 pts | Gemini       |

- Criterio de AW: *"Documentar la acción específica que se realizó para la recuperación del servicio"*
- Para Gemini, AM/AN/AO siguen siendo solo contexto: la fuente 4 se decide únicamente por el texto de AW
- AM/AN/AO vienen vacías en ~61% de los tickets (80.8% de ellos de TI-SOPORTE / ATS LIV): esos
  tickets tienen Solución máx. 23

### AW vacío o inválido

Si AW está vacío o contiene un valor inválido (en un ticket evaluable): las fuentes AW de las tres dimensiones = 0
automáticamente, **sin llamar a Gemini**. Los Tiers sí suman (máx. 15 + 15 + 27 = 57 pts).
En cada justificación, `"RESOLUCION: Sin contenido válido"` va después del resultado de los Tiers.

### Resumen de fórmulas

```text
score_dispositivo = 5·[AP] + 5·[AQ] + 5·[AR] + 5·[Gemini: CI en AW]         (máx. 20)
score_sintoma     = 5·[AF] + 5·[AG] + 5·[AH] + 15·[Gemini: síntoma en AW]   (máx. 30)
score_solucion    = 9·[AM] + 9·[AN] + 9·[AO] + 23·[Gemini: acción en AW]    (máx. 50)
[X] = 1 si la celda es válida / Gemini dice que cumple; 0 si no
```

Sin IA (o con AW inválido) el máximo por ticket es 57 pts.

### Campos eliminados del scoring

- **Impacto:** no existe campo objetivo en el Excel
- **Causa:** decisión del líder

---

## El agente de IA — dos momentos, un mismo modelo

Se usa el mismo modelo Gemini en dos contextos completamente distintos, con prompts de sistema
separados y sin compartir estado entre sí.

### Momento 1 — Evaluador batch (durante el procesamiento)

- **Cuándo corre:** una sola vez, al procesar el archivo
- **Qué hace:** lee AW de cada ticket y evalúa si cumple los criterios del estándar de Liverpool
- **Input por lote:** lista de tickets con `incident_number`, texto de AW, valores de AF/AG/AH,
  AM/AN/AO, AP/AQ/AR, y el contenido de `GestionAtencionIncidentes.md`
- **Output:** `EvaluacionLote` con scores booleanos + justificaciones por ticket
- **Volumen:** ~1,263 lotes de 50 tickets (63,147 cerrados/resueltos con AW válido), 10 workers en paralelo
- La evaluación **no es solo presencia de texto** — verifica relevancia y especificidad técnica

### Momento 2 — Chat analítico (post-procesamiento)

- **Cuándo corre:** bajo demanda, cuando el usuario escribe una pregunta
- **Qué hace:** responde preguntas sobre los datos y scores ya calculados
- **Input:** pregunta del usuario + descripción del DataFrame (estadísticas, rangos, totales —
  **no** el DataFrame completo) + herramientas de function calling
- **Output:** respuesta en lenguaje natural basada en datos reales
- **Importante:** trabaja sobre los resultados del Momento 1, nunca re-evalúa tickets ni accede al Excel crudo

Ejemplos de preguntas que responde el chat:

- "¿Cuántos tickets de TERMINAL POS tienen score menor a 50?"
- "¿Cuál es el promedio de score por prioridad?"
- "Muéstrame los 10 tickets con score más bajo"
- "¿Por qué el ticket INC000123 sacó 30 puntos?" → lee la justificación ya calculada

### Schema pydantic — evaluación de tickets (Momento 1)

```python
class EvaluacionTicket(BaseModel):
    incident_number: str
    dispositivo_en_aw: bool         # ¿se menciona el CI en AW?
    sintoma_cumple: bool            # ¿AW describe técnicamente el síntoma?
    solucion_cumple: bool           # ¿AW documenta la acción específica?
    justificacion_dispositivo: str  # solo sobre AW; Python agrega AP/AQ/AR
    justificacion_sintoma: str
    justificacion_solucion: str

class EvaluacionLote(BaseModel):
    resultados: list[EvaluacionTicket]
```

### Schema pydantic — chat (Momento 2)

```python
class RespuestaChat(BaseModel):
    fuera_de_scope: bool  # True si la pregunta no es sobre el Excel procesado
    respuesta: str        # respuesta al usuario; mensaje estándar si fuera_de_scope
```

Si `fuera_de_scope = True` → respuesta estándar:
*"Solo puedo responder preguntas sobre el análisis del Excel cargado."*

### Herramientas de function calling (chat)

Gemini decide qué herramienta usar; Python ejecuta sobre el DataFrame real.

| Herramienta                       | Descripción                                        |
|-----------------------------------|----------------------------------------------------|
| `contar(filtro)`                  | Cuenta tickets que cumplen una condición           |
| `promedio_por(columna)`           | Score promedio agrupado por una columna categórica |
| `top_tickets(criterio, n, orden)` | Top N tickets ordenados por score (asc o desc)     |
| `detalle_ticket(incident_number)` | Datos completos + justificaciones de un ticket     |

Lista extensible — se pueden agregar herramientas sin cambiar la arquitectura base.

---

## DataFrame interno vs Excel de salida

### DataFrame interno (Cloud Storage como `.parquet`)

Incluye todas las columnas para dashboards y chat:

- `IncidentNumber`, `PRIORIDAD`, `Priority`
- `CategorizationTier1`, `CategorizationTier2`, `CategorizationTier3` (AF/AG/AH)
- `ResolutionCategoryTier1`, `ResolutionCategoryTier2`, `ResolutionCategoryTier3` (AM/AN/AO)
- `ClosureProductCategoryTier1`, `ClosureProductCategoryTier2`, `ClosureProductCategoryTier3` (AP/AQ/AR)
- `RESOLUCION` (AW)
- `AssignedSupportOrganization`, `AssignedGroup`, `LastResolvedDate`, `Status`
- `score_total`, `score_dispositivo`, `score_sintoma`, `score_solucion`
- `justificacion_dispositivo`, `justificacion_sintoma`, `justificacion_solucion`

### Excel de salida (descargable)

Versión resumida, una fila por ticket:

| #  | Columna                     | Descripción                                        |
|----|-----------------------------|----------------------------------------------------|
| 1  | `IncidentNumber`            | ID del ticket                                      |
| 2  | `Status`                    | Estado del ticket                                  |
| 3  | `Dispositivo`               | Valor de AR; vacío si inválido                     |
| 4  | `score_total`               | 0–100 (vacío si el ticket no está cerrado)         |
| 5  | `score_dispositivo`         | 0–20                                               |
| 6  | `score_sintoma`             | 0–30                                               |
| 7  | `score_solucion`            | 0–50                                               |
| 8  | `justificacion_dispositivo` | Python arma: resultado AP/AQ/AR + Gemini sobre AW  |
| 9  | `justificacion_sintoma`     | Python arma: resultado AF/AG/AH + Gemini sobre AW  |
| 10 | `justificacion_solucion`    | Python arma: resultado AM/AN/AO + Gemini sobre AW  |

Incluye todos los tickets; los no cerrados con scores vacíos y justificación "No evaluado".

---

## Flujo completo del sistema

### Fase 1 — Carga

1. Usuario abre la app → página con dos columnas
2. Arrastra o selecciona el `.xlsx`
3. Botón "Analizar" se habilita

### Fase 2 — Procesamiento asíncrono

1. Flask recibe el archivo → genera `session_id` UUID → arranca job asíncrono
2. pandas lee solo columnas relevantes por nombre de encabezado (descarta AL, AS, AI, AJ, AK)
3. Limpieza: normaliza texto en Tiers, marca valores inválidos
4. Evalúa AP/AQ/AR directamente (Python, sin IA) → 5 pts c/u si valor válido
5. Marca como no evaluables los tickets que no están Cerrado/Resuelto (sin score, sin Gemini).
   De los cerrados, los de AW vacío/inválido reciben 0 en AW, sin llamar a Gemini
6. Tickets con AW válido (~95%) → se dividen en lotes de 50
7. 10 workers en paralelo envían cada lote a Gemini (Momento 1):
   - Gemini analiza el texto de AW de cada ticket
   - Evalúa si menciona el dispositivo, describe el síntoma técnicamente y documenta la solución
   - Compara contra los criterios de `GestionAtencionIncidentes.md`
   - Devuelve `EvaluacionLote` con scores booleanos + justificaciones
8. Python calcula `score_total` y arma `justificacion_dispositivo` completa
9. Guarda el DataFrame completo en Cloud Storage como `.parquet` con el `session_id`
10. Frontend recibe progreso en tiempo real vía SSE → barra de progreso

### Fase 3 — Resultados

1. Procesamiento completo → UI se actualiza automáticamente
2. Columna derecha: se renderizan las gráficas de dashboards
3. Se habilitan: "Descargar Excel", "Abrir Chat", "Descargar PDF" (cuando esté la plantilla)

### Fase 4 — Interacción post-análisis (independientes entre sí)

- **A) Descargar Excel:** Flask lee `.parquet` de Cloud Storage → genera `.xlsx` con 10 columnas → descarga en el navegador
- **B) Descargar PDF:** ⚠️ pendiente de plantilla del líder
- **C) Chat (Momento 2):** usuario escribe pregunta → Flask llama a Gemini con contexto del
  DataFrame (estadísticas, no datos crudos) + herramientas de function calling → Gemini decide
  qué herramienta usar → Python ejecuta sobre el `.parquet` → Gemini formula respuesta en
  lenguaje natural → se muestra en el panel

### Procesamiento asíncrono — detalle

- 63,147 tickets cerrados con AW válido → ~1,263 lotes de 50 tickets
- 10 workers paralelos con `concurrent.futures.ThreadPoolExecutor`
- Tiempo estimado: 5–15 minutos según latencia de Gemini
- Fallo de un lote → se reintenta solo ese lote (`jobs._evaluate_with_retries`): 429/5xx → hasta 7 esperas de 5 a 60 s
  (~4 min); respuesta vacía o cortada → se divide a la mitad; otros errores → `MAX_RETRIES` (3)
- Progreso en tiempo real vía SSE (Server-Sent Events)
- ⚠️ **Pendiente:** guardar el JSON crudo de cada lote para que el proceso sea retomable (hoy NO lo es:
  si se cae, se reinicia completo). Sirve también para auditoría y para recalcular sin volver a llamar al modelo

### Estado de sesión — Cloud Storage

Cloud Run es efímero. El DataFrame procesado **no** se guarda en RAM.

- Cada análisis genera un `session_id` UUID
- El DataFrame se serializa como `.parquet` y se sube a Cloud Storage
- Todos los requests posteriores (chat, descargas, dashboards) leen desde Cloud Storage
- El `session_id` vive en la sesión de Flask del cliente

---

## Reporte PDF

**⚠️ PENDIENTE:** el líder entregará una plantilla. **No inventar diseño ni estructura.**
El reporte resume la información del Excel de salida y expone el análisis hecho.

---

## UI — Estructura de la página

> **Sistema de diseño:** seguir los tokens, paleta de gráficas, estados de página, textos y
> componentes definidos en [`LiverSystemDesign.md`](LiverSystemDesign.md). Prototipo visual de
> referencia (contenido de ejemplo, no de tickets): `TemplatePreliminar/template1_preeliminar.html`.

### Layout general

- **Navbar:** rosa Liverpool `#E10098` (⚠️ validar con el líder) + logo Liverpool + botón **"Abrir chat"** a la derecha
- **Dos columnas:** izquierda (acciones, 4/12) | derecha (dashboards, 8/12)

### Columna izquierda

1. **Zona de carga:** drag & drop o selector de archivo `.xlsx`
2. **Botón "Analizar":** deshabilitado hasta que haya archivo
3. **Barra de progreso:** visible durante el procesamiento (SSE)
4. **Botón "Descargar Excel":** habilitado tras análisis completo
5. **Botón "Descargar reporte PDF":** ⚠️ pendiente de plantilla
6. **KPIs rápidos (siempre sobre los cerrados):** tickets evaluados, score promedio, % con AW vacío

### Panel de chat (drawer derecho)

- Se abre con el botón **"Abrir chat"** del navbar como drawer que aparece encima del contenido desde el lado **derecho**
- Ancho fijo de **420px** (pantalla completa en móvil); la columna izquierda sigue visible detrás
- Se cierra con **[×]**, clic en el fondo o `Esc`
- Dentro: historial de mensajes (arriba) + sugerencias rápidas + input de texto (abajo)
- El historial se conserva mientras dure la sesión del navegador
- Gemini responde usando function calling sobre el DataFrame procesado (Momento 2)
- No disponible antes de procesar el Excel — "Abrir chat" permanece deshabilitado hasta que el análisis esté completo

### Columna derecha — Dashboards

Gráficas generadas por Python + Plotly tras el análisis. Plotly renderiza en el navegador con
interactividad (hover, zoom) y botón de descarga como PNG integrado. Placeholder visible antes
de procesar. Solo muestra el análisis actual (sin historial).

**Selector de vista** (pestañas arriba de las gráficas, `/analysis/results?vista=…`):

- **Cerrados** (por defecto): Cerrado + Resuelto → las 9 gráficas + Top 10 (calidad de documentación)
- **No cerrados**: sin score → solo volumen: tickets por estado, por prioridad (pie) y por grupo
  técnico (top 10, apilado por estado)

Cambiar de vista no vuelve a llamar a Gemini: se filtra el mismo `.parquet`.

Las gráficas son **100% Python/pandas** — Gemini no participa en su generación.

#### Gráficas confirmadas

1. **Distribución de scores totales** (barras) — rangos 0–20 / 21–40 / 41–60 / 61–80 / 81–100; volumen de tickets por rango
2. **Cumplimiento por dimensión** (barras horizontales) — % de tickets que aprueban Dispositivo / Síntoma / Solución; identifica qué dimensión falla más
3. **Score promedio por prioridad** (barras) — 01-CRITICO vs 02-ALTO vs 03-MEDIO vs 04-BAJO; ¿los tickets críticos están mejor documentados?
4. **Score promedio por tipo de producto** (barras) — por `ClosureProductCategoryTier1` (AP): HARDWARE / SOFTWARE / RED / etc.
5. **Score promedio por grupo técnico** (barras horizontales, top 10) — por `AssignedGroup`; señala qué equipo documenta mejor o peor
6. **Distribución de tickets por prioridad** (pie) — volumen CRITICO / ALTO / MEDIO / BAJO; contexto general del dataset
7. **Heatmap: score por grupo técnico × dimensión** — filas = top 10 grupos técnicos, columnas = Dispositivo / Síntoma / Solución
8. **Tickets con AW vacío vs con AW lleno por grupo técnico** (barras apiladas) — distingue score 0 por AW vacío vs score 0 por mala documentación
9. **Evolución temporal del score promedio** (línea por mes) — score promedio mensual agrupado por `LastResolvedDate`; ¿mejora o empeora la documentación con el tiempo?
10. **Tabla: Top 10 tickets con score más bajo** — ticket + score + justificaciones; accionable para retroalimentar técnicos

---

## Decisiones confirmadas

| Decisión                          | Valor                                                              |
|-----------------------------------|--------------------------------------------------------------------|
| Columnas AL y AS                  | Descartadas (fórmulas CONCATENATE)                                 |
| Columnas AI, AJ, AK               | Descartadas (82–90% similares a AP/AQ/AR; AR es el CI definitivo)  |
| AK como fallback de AR            | No se usa                                                          |
| Tickets evaluados                 | Solo `Status` Cerrado/Resuelto; el resto sin score (vista "No cerrados") |
| Tickets de prueba                 | Se evalúan normal (sin filtro por palabra clave)                   |
| Formatos de entrada               | `.xlsx` y `.ods`                                                   |
| AW sin letras ni dígitos (`.`, `-`) | Se trata como AW inválido (0 pts, sin llamar a Gemini)           |
| Formato `LastResolvedDate`        | `MM/DD/YYYY, hh:mm:ss AM/PM` (ej: `05/07/2026, 12:05:22 PM`)       |
| Mayúsculas en Tiers               | Se normalizan a MAYÚSCULAS (`Hardware` → `HARDWARE`)               |
| Lectura de columnas               | Por nombre exacto de encabezado (los exports de Helix siempre lo conservan), no por índice; columnas extra u otro orden no afectan |
| Textos visibles                   | Usan el encabezado del Excel o "resolución", nunca la letra de columna (AW, AP…); las letras de este documento son solo referencia del archivo actual |
| Entrada a la app                  | Excel original completo; pandas filtra columnas relevantes         |
| Agente evaluador (Momento 1)      | Batch, una sola pasada, evalúa AW contra criterios del .md         |
| Agente chat (Momento 2)           | Bajo demanda, trabaja sobre resultados ya calculados               |
| Impacto                           | Eliminado del scoring                                              |
| Causa                             | Eliminada del scoring (decisión del líder)                         |
| AW vacío/inválido                 | Fuentes AW = 0 sin llamar IA; solo suman Tiers (máx. 57)           |
| Evaluación de AW                  | Objetiva — cumplimiento contra criterios del .md                   |
| Contexto Tier vacío               | No penaliza la evaluación de AW                                    |
| `justificacion_dispositivo`       | Python arma: AP/AQ/AR (regla fija) + Gemini sobre AW               |
| Síntoma (30 pts)                  | AF/AG/AH 5 pts c/u (Python) + AW 15 pts (Gemini)                   |
| `justificacion_sintoma`           | Python arma: AF/AG/AH (regla fija) + Gemini sobre AW               |
| Solución (50 pts)                 | AM/AN/AO 9 pts c/u (Python) + AW 23 pts (Gemini)                   |
| Schema evaluación                 | Lista de `EvaluacionTicket` con `incident_number` por lote         |
| CI del equipo                     | AR contiene modelo/tipo (válido en ITIL)                           |
| Número de serie                   | No disponible en este Excel                                        |
| Procesamiento                     | Asíncrono, lotes de 50, 10 workers paralelos, SSE progreso         |
| Estado de sesión                  | Cloud Storage (`.parquet` por `session_id` UUID)                   |
| Historial de análisis             | No requerido — solo análisis del archivo actual                    |
| Output principal                  | Excel con 10 columnas definidas (incluye `Status`)                 |
| Output secundario                 | PDF (pendiente de plantilla del líder)                             |
| Chat IA                           | Solo disponible tras procesar el Excel                             |
| Chat IA — scope                   | Solo responde sobre datos del Excel procesado                      |
| Chat IA — implementación          | google-genai + function calling (`mode=ANY`); la respuesta final llega por la herramienta `responder(fuera_de_scope, respuesta)` y se valida con `RespuestaChat` |
| Chat IA — filtros                 | Estructurados (columna, operador, valor) con lista blanca; nunca `eval`/`df.query` |
| Tickets que Gemini no evalúa      | 429/5xx: esperas de 5 a 60 s (~4 min por lote, no gastan `MAX_RETRIES`); respuesta cortada: se divide el lote; tras agotar los reintentos quedan en 0 con justificación "No se pudo evaluar con IA…"; el análisis no se detiene y se reporta el conteo |
| Dispositivo en AW                 | Cumple si nombra un equipo o un componente (basta "mouse", "disco duro") o lo identifica por serie, modelo, IP o n.º de caja/equipo; "el equipo" solo no cumple |
| Síntoma en AW                     | Es lo observado antes de intervenir; las acciones del técnico no son síntoma |
| Solución en AW                    | Reemplazar/reparar/reinstalar/conectar/configurar un componente nombrado cumple aunque sea breve; reiniciar un equipo identificado que queda operando cumple; despliegue/actualización sin decir qué corrigió, o revisar sin acción de recuperación, no cumple |
| Ejemplos del prompt               | Inventados: nunca copiar textos del set de validación (infla las métricas) |
| Motor recomendado (calibración)   | Gemini 3.5-flash-lite supera a Ollama (08/12: Síntoma kappa 0.81 vs 0.47; 1.1 vs 31 s/ticket). Ollama queda como opción local sin enviar datos |
| Cloud Storage                     | Se activa con `GCS_BUCKET`; sin él, disco local. Configurar regla de ciclo de vida para borrar `sessions/` |
| Chat IA — alternativas descartadas| Vertex AI Search (RAG) y BigQuery — innecesariamente complejos     |
| Librería de gráficas              | Plotly — interactivo en navegador, descarga PNG integrada          |
| Generación de gráficas            | 100% Python/pandas — Gemini no participa                           |
| Sistema de diseño                 | `LiverSystemDesign.md` — solo modo claro                           |
| Layout                            | 2 columnas (4/12 acciones \| 8/12 dashboards)                      |
| Chat — ubicación                  | Drawer derecho de 420px; botón "Abrir chat" en el navbar           |

---

## Set de validación (calibración del evaluador)

- `data/evaluacionAWmanual.ods`: 49 tickets reales con AW etiquetado a mano por el usuario (Sí/No por dimensión +
  justificación). Distribución de "Sí" (tras corrección del 09/12/2026): Dispositivo 33, Síntoma 7, Solución 30.
  Respaldos previos: `data/evaluacionAWmanual_respaldo_20261208.ods` `…_20261209.ods` (Dispositivo 20, Solución 31)
  y `…_20261209b.ods` (Síntoma 6, Solución 30).
- `data/evaluacionAWmanual_anon.ods` + `data/calibracion/contexto_anon.parquet`: copia anonimizada (nombres, IDs,
  folios, series, IPs, tienda falsos; contenido técnico intacto) para usar Gemini gratuito. `mapa_anon.csv` cruza
  ID falso ↔ real (no compartir). **Si se corrigen etiquetas hay que regenerar la copia anonimizada:**
  `python -I data/calibracion/anonimizar_etiquetas.py .` (vive en `data/` porque contiene los nombres reales;
  si aparece un nombre nuevo en el AW, agregarlo a su lista `NOMBRES`).
- `scripts/calibrar_aw.py` corre esos tickets por el motor elegido (con los Tiers del `.parquet` más reciente
  o `--contexto`) y reporta coincidencia, kappa y aciertos por clase; el detalle va a `data/calibracion/`.
- Síntoma está desbalanceado (7 de 49 "Sí"): no basta la coincidencia, revisar `si_detectados_%` y kappa.

Resultados del 08/12/2026 (etiquetas previas a la corrección del 09/12, no comparables con corridas nuevas; 49 tickets, kappa Dispositivo / Síntoma / Solución):

| Corrida | Kappa D / Si / So | s/ticket |
|---------|-------------------|----------|
| Ollama qwen3:30b-a3b, prompt original (etiquetas corregidas) | 0.78 / 0.34 / 0.36 | 27.8 |
| Ollama qwen3:30b-a3b, prompt nuevo | 0.55 / 0.47 / 0.64 | 31.4 |
| Gemini 3.5-flash-lite, prompt nuevo (anonimizado) | 0.33 / **0.81** / 0.64 | **1.1** |

Resultado del 09/12/2026 (49 tickets, etiquetas y prompt corregidos, Gemini 3.5-flash-lite): kappa **0.80 / 0.91 / 1.00**,
0.9 s/ticket. Es optimista: reglas y etiquetas se ajustaron viendo estos mismos tickets. Validación independiente
pendiente con `data/evaluacionAWmanual_2.xlsx` (50 tickets nuevos, la mitad con indicio de síntoma; no ajustar el
prompt con ellos antes de medir). Esa muestra excluye textos repetidos y notas de más de 1,500 caracteres.

La caída de Dispositivo se debía sobre todo a 13 notas que nombran un componente y estaban etiquetadas "No"
(corregidas a "Sí" el 09/12/2026).
`gemini-3.5-flash` dio 503 (saturado) — pendiente de probar.

## Motores de IA, privacidad y modelos locales

- **Vertex AI (`GCP_PROJECT`)** es el destino de producción (cuenta empresarial, pendiente #4). Gana sobre la API key.
- **`GEMINI_API_KEY` (AI Studio)** solo para pruebas. En el plan gratuito Google puede usar los datos enviados:
  no mandar tickets reales sin autorización del líder. Con la key puesta, dejar `EVALUATOR_BACKEND=stub` para que
  "Analizar" no envíe los ~63k tickets (y no choque con la cuota); la calibración usa `--motor gemini` explícito.
  La key va solo en `.env` (nunca en `.env.example`, nunca en el chat).
- **Ollama (local)**: nada sale de la laptop. Equipo del usuario: ThinkPad, Core Ultra 5, 32 GB RAM, sin GPU NVIDIA
  (corre en CPU). Instalado: `qwen3:30b-a3b` (MoE, ~18 GB, mejor balance calidad/velocidad en CPU).
  Alternativas: `gpt-oss:20b` (MoE, poner razonamiento bajo), `gemma3:12b`; densos de 27–32B caben pero son muy lentos.
  Viable para calibrar (49 tickets); NO para los 63k en CPU (días/semanas). `OLLAMA_THINK=false` desactiva el
  modo de razonamiento de Qwen3.
- **Descartado por ahora:** fine-tuning (requiere cientos de etiquetas) y Google Colab gratuito (cuenta personal →
  problema de privacidad; no sirve como servidor). Colab Enterprise/Workbench requiere la misma cuenta GCP.
- **Estimación de tokens del análisis completo** (para presupuesto): ~9M de entrada y ~4–6M de salida por corrida.
  Las justificaciones de Gemini promedian ~9 palabras: ya no hace falta acortarlas. Deduplicar textos bajaría ~55% las evaluaciones.

### Qué recibe el evaluador

`jobs._ticket_payload` arma por ticket `{incident_number, categorizacion[3], resolucion_tiers[3],
producto_cierre[3], resolucion}`; `evaluator` lo serializa con `json.dumps` en el mensaje del usuario, después del
system prompt (`evaluator_system.md` + `GestionAtencionIncidentes.md`). La respuesta es JSON forzado al schema
`EvaluacionLote` (Gemini: `response_schema`; Ollama: `format`) y se valida con pydantic. En calibración las
etiquetas humanas **nunca** se envían al modelo. Salida de `calibrar_aw.py`: tabla en consola (coincidencia,
kappa, Sí detectados, No acertados, tiempo y estimado para 63k) + Excel con hojas Resumen / Discrepancias / Detalle.

## Estado actual y próximos pasos

**Hecho el 08/12/2026:** calibración base en Ollama y Gemini; reglas de Dispositivo/Síntoma/Solución en el prompt; bug de
AW con `===`; `lote.meta` con respuesta cruda, tokens y tiempos (paso A del JSON por lote); tests aislados del `.env`.

**Hecho el 09/12/2026** (commit `251e5b4`, 102 tests):

- Criterios de AW decididos por el usuario y aplicados a etiquetas, prompt y copia anonimizada. Etiquetas cambiadas:
  13 de Dispositivo → Sí; Solución 225019, 242292 y 266127 → No, 249819 y 255303 → Sí; Síntoma 225019 y 254261 → Sí,
  246314 → No. Calibración con Gemini: kappa 0.80 / 0.91 / 1.00.
- Reintentos ante saturación/cuota y división de lotes con respuesta cortada; la calibración avisa "RESULTADO PARCIAL".
- Textos visibles por encabezado, sin letras de columna; tests de lectura con columnas extra y en otro orden.
- Arreglo de la subida con `SECRET_KEY` vacía. Archivo completo re-analizado en modo `stub` (223 tickets con `===` recuperados).
- Limpieza de sesiones y reportes de calibración viejos (a la Papelera); se conservan los 3 respaldos de etiquetas.

**Siguiente:**

1. **Usuario:** etiquetar `data/evaluacionAWmanual_2.xlsx` (50 tickets nuevos, sin ver respuestas de la IA; al 10/12/2026
   sin etiquetas guardadas). No comentar ni pre-evaluar esos tickets antes de que termine.
2. Anonimizar ese archivo (el script actual solo conoce los nombres del primer set y sus rutas) y calibrar **una vez**
   con Gemini 3.5-flash-lite. Meta: kappa cercano a 0.8 por dimensión.
3. Propuesto, falta el visto bueno del usuario: evaluar una sola vez las notas idénticas (63,147 → ~28,100) y copiar el
   resultado a las repetidas.
4. Propuesto, falta el visto bueno: JSON por lote para reanudar el análisis (paso C: la calibración guarda `lote.meta` e
   imprime tokens/tiempos; B + D + E: storage, jobs retomable, botón "Reanudar"). Hacerlo antes del análisis completo con Vertex.
5. Pendientes de decisión: `NO APLICA` (AG) y `GENERAL` (AH) ¿inválidos?; borrar `input.xlsx` tras procesar;
   Dockerfile + Cloud Run (compilar Tailwind en el build). Ollama: optimizar solo si se sigue usando.

Notas de trabajo:

- Los `.parquet` anteriores a la regla de Status (sin columna `evaluable`) se ignoran: hay que re-analizar.
- El usuario hace `git add/commit/push` manualmente: darle los comandos, no ejecutarlos.
- El usuario corre a mano los scripts largos (calibración, app): darle el comando y preguntar antes de ejecutar.
- Forma de trabajo: una sesión por tema; al terminar, `/cierre` (`.claude/commands/cierre.md`) corre tests,
  actualiza esta sección y da los comandos de git. Autocompact configurado cerca de 400k tokens.
  Cada tema/día en un **chat nuevo** (arranca solo con este archivo); volver a un chat viejo solo para
  continuar algo a medias del mismo tema.
- Plan sugerido: (1) validar con los 50 tickets nuevos, (2) deduplicar notas + JSON por lote, (3) resultados al líder,
  (4) Dockerfile + guía Cloud Run.

## Documento de referencia del estándar

Archivo: `reference/GestionAtencionIncidentes.md`. Las reglas que aplica el evaluador están en
`app/prompts/evaluator_system.md`, sección "Criterios" (editarlo cambia la evaluación).

Plantilla obligatoria (Nota de Solución):

- **Dispositivo/componente:** CI correcto y correspondiente a la falla
- **Síntoma:** descripción técnica de los signos de la falla
- ~~Impacto~~ — eliminado
- **Solución:** acción específica para la recuperación del servicio
- ~~Causa~~ — eliminada

---

## Pendientes bloqueantes

| # | Pendiente                                              | Bloquea                              |
|---|--------------------------------------------------------|--------------------------------------|
| 1 | Plantilla PDF del reporte                              | Generación de PDF                    |
| 2 | Validar rosa `#E10098` propuesto                       | Navbar / UI                          |
| 3 | Validar logo (está en base64 dentro del template; extraer a `static/img/`) | Navbar / UI      |
| 4 | ID del proyecto GCP con Vertex AI                      | Integración con Gemini               |
| 5 | Confirmación de gráficas de dashboards                 | Columna derecha de la UI             |
| 6 | Puntaje mínimo para ticket "aprobado"                  | Umbral en reportes y dashboards      |
| 8 | Uso de `Summary` (O): contexto para Síntoma o descartar | Input del agente / DataFrame interno |
| 9 | Confirmar modelo Gemini vigente en Vertex AI (candidatos: `gemini-3.5-flash` / `-flash-lite`) | Integración con Gemini |
| 10 | Autorización del líder para usar Gemini gratuito (aun con datos anonimizados) | Calibración con Gemini   |
| 11 | ¿Deben calificarse los ~19,800 "Ticket resuelto automaticamente"? No parecen escritos por un técnico y bajan el promedio | Promedios y dashboards |
