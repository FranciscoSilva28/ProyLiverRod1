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
python scripts/calibrar_aw.py --motor ollama --modelo qwen3:30b-a3b   # calibración vs etiquetas manuales
tools\tailwindcss.exe -c tailwind.config.js -i app/static/css/input.css -o app/static/css/output.css --minify
```

- `tools/tailwindcss.exe` es el ejecutable standalone de Tailwind v3.4.17 (no está en git). Recompilar el CSS tras cambiar clases en templates o JS (agregar `--watch` mientras se trabaja en la UI).
- Sin `GCP_PROJECT` ni `GEMINI_API_KEY` en `.env` la app corre en **modo sin IA**: solo puntúan los Tiers (máx. 57) y la UI muestra un aviso.
- Motor del evaluador: `EVALUATOR_BACKEND=gemini|ollama|stub` (vacío = automático). Mismo prompt y schema en ambos;
  el chat siempre usa Gemini. Con Ollama en CPU usar `BATCH_SIZE=5` y `MAX_WORKERS=1`. Ver `.env.example`.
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

- **63,323 tickets** con AW válido (95%); con la regla de Status solo van a la IA los **62,924** cerrados/resueltos con AW válido
- **3,329 tickets** con AW vacío/inválido (5%) — 0 en AW automático, sin llamar a Gemini

### Cobertura por columna

| Columna                          | Con contenido válido | Vacíos / SIN DATOS |
|----------------------------------|----------------------|--------------------|
| AW (RESOLUCION)                  | 63,323 tickets (95%) | 3,329 tickets (5%) |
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
En cada justificación, `"AW sin contenido válido"` va después del resultado de los Tiers.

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
- **Volumen:** ~1,259 lotes de 50 tickets (62,924 cerrados/resueltos con AW válido), 10 workers en paralelo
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

- 63,323 tickets con AW válido → ~1,267 lotes de 50 tickets
- 10 workers paralelos con `concurrent.futures.ThreadPoolExecutor`
- Tiempo estimado: 5–15 minutos según latencia de Gemini
- Fallo de un lote → reintento automático solo de ese lote (máx. 3 intentos)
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
| Lectura de columnas               | Por nombre de encabezado, no por índice                            |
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
| Tickets que Gemini no evalúa      | Tras `MAX_RETRIES` (con espera exponencial) quedan en 0 con justificación "No se pudo evaluar con IA…"; el análisis no se detiene y se reporta el conteo |
| Dispositivo en AW (provisional)   | Basta una referencia reconocible al equipo/componente; no tiene que coincidir textual con AP/AQ/AR (⚠️ pendiente #7) |
| Cloud Storage                     | Se activa con `GCS_BUCKET`; sin él, disco local. Configurar regla de ciclo de vida para borrar `sessions/` |
| Chat IA — alternativas descartadas| Vertex AI Search (RAG) y BigQuery — innecesariamente complejos     |
| Librería de gráficas              | Plotly — interactivo en navegador, descarga PNG integrada          |
| Generación de gráficas            | 100% Python/pandas — Gemini no participa                           |
| Sistema de diseño                 | `LiverSystemDesign.md` — solo modo claro                           |
| Layout                            | 2 columnas (4/12 acciones \| 8/12 dashboards)                      |
| Chat — ubicación                  | Drawer derecho de 420px; botón "Abrir chat" en el navbar           |

---

## Set de validación (calibración del evaluador)

- `data/evaluacionAWmanual.ods`: 49 tickets reales con AW etiquetado a mano (Sí/No por dimensión +
  justificación). Distribución de "Sí": Dispositivo 11, Síntoma 6, Solución 32.
- `scripts/calibrar_aw.py` corre esos tickets por el motor elegido (con los Tiers del `.parquet` más reciente
  como contexto) y reporta coincidencia, kappa y aciertos por clase; el detalle va a `data/calibracion/`.
- Síntoma está desbalanceado (6 de 49 "Sí"): no basta la coincidencia, revisar `si_detectados_%` y kappa.
- Reglas derivadas del etiquetado (aplicar al prompt cuando se confirmen): una acción genérica (despliegue,
  reinicio, ajuste, validación) sin decir qué se desplegó/reinició/ajustó o qué corrigió **no** cumple Solución.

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
  Las justificaciones son ~80% de la salida: acortarlas (≤10 palabras o solo cuando no cumple) reduce tiempo y costo.

### Qué recibe el evaluador

`jobs._ticket_payload` arma por ticket `{incident_number, categorizacion[3], resolucion_tiers[3],
producto_cierre[3], resolucion}`; `evaluator` lo serializa con `json.dumps` en el mensaje del usuario, después del
system prompt (`evaluator_system.md` + `GestionAtencionIncidentes.md`). La respuesta es JSON forzado al schema
`EvaluacionLote` (Gemini: `response_schema`; Ollama: `format`) y se valida con pydantic. En calibración las
etiquetas humanas **nunca** se envían al modelo. Salida de `calibrar_aw.py`: tabla en consola (coincidencia,
kappa, Sí detectados, No acertados, tiempo y estimado para 63k) + Excel con hojas Resumen / Discrepancias / Detalle.

## Estado actual y próximos pasos

1. **Correr la calibración base** con el prompt actual (aún no corrida):
   `python scripts/calibrar_aw.py --motor ollama --modelo qwen3:30b-a3b --limite 5` → luego los 49 completos.
   Después, Gemini con API key si el líder lo autoriza, y comparar.
2. Revisar la hoja Discrepancias → agregar reglas al prompt (ej. "acción genérica no cumple Solución") y re-medir.
3. Según el tiempo medido: acortar justificaciones.
4. Implementar JSON crudo por lote (retomable) antes del análisis completo con Gemini.
5. Pendientes de decisión: `NO APLICA` (AG) y `GENERAL` (AH) ¿inválidos?; borrar `input.xlsx` tras procesar;
   Dockerfile + Cloud Run (compilar Tailwind en el build).

Notas de trabajo:

- Los `.parquet` anteriores a la regla de Status (sin columna `evaluable`) se ignoran: hay que re-analizar.
- El usuario hace `git add/commit/push` manualmente: darle los comandos, no ejecutarlos.

## Documento de referencia del estándar

Archivo: `GestionAtencionIncidentes.md`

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
| 7 | Exactitud de mención dispositivo en AW                 | Prompt del agente de evaluación      |
| 8 | Uso de `Summary` (O): contexto para Síntoma o descartar | Input del agente / DataFrame interno |
| 9 | Confirmar modelo Gemini vigente en Vertex AI           | Integración con Gemini               |
