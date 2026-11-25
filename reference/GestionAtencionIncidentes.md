# Información Clave sobre el Proceso de Gestión de Incidentes
*Alineada con nuestras políticas y procesos actualizados.*

---

## 1. Atención y Solución de Incidentes

### Matriz de Prioridad (Urgencia vs. Impacto)

**Prioridad:** Combinación de urgencia e impacto, que determina el orden de atención de los incidentes.

| Impacto \ Urgencia | 1 Crítica<br>*(Extenso generalizado)* | 2 Alta<br>*(Significativo amplio)* | 3 Media<br>*(Moderado limitado)* | 4 Baja<br>*(Menor localizado)* |
| :--- | :---: | :---: | :---: | :---: |
| **1 Crítico**<br>*(Empresa)* | **Crítica**<br>(1 hora) | **Crítica**<br>(1 hora) | **Alta**<br>(3 horas) | **Alta**<br>(3 horas) |
| **2 Alta**<br>*(Localidad)* | **Crítica**<br>(1 hora) | **Alta**<br>(3 horas) | **Alta**<br>(3 horas) | **Media**<br>(24 horas) |
| **3 Media**<br>*(Departamento)* | **Alta**<br>(3 horas) | **Media**<br>(24 horas) | **Media**<br>(24 horas) | **Media**<br>(24 horas) |
| **4 Baja**<br>*(Usuario)* | **Baja**<br>(120 horas) | **Baja**<br>(120 horas) | **Baja**<br>(120 horas) | **Baja**<br>(120 horas) |

> **Leyenda:** 
> - ■ **MIM**
> - ■ **IMoD**

---

### Tablas de Referencia de Impacto

#### Equivalencia de Impacto
| Equivalencia | Efecto |
| :--- | :--- |
| **Empresa** | Se extiende a toda la compañía |
| **Localidad** | Se focaliza en una localidad específica |
| **Departamento** | Involucra un área dentro de una localidad en particular |
| **Usuario** | Cuando se refiere a una persona en específico |

#### Valor y Descripción de Impacto
| Valor | Descrip. | Efecto |
| :---: | :--- | :--- |
| **1** | **Crítica** | Incidente que detiene procesos clave de negocio en toda la empresa. |
| **2** | **Alta** | Incidente que detiene procesos clave de negocio y puede ser solventado de forma operativa. |
| **3** | **Media** | Evento que no afecta procesos clave de negocio, pero sí de importancia para la operación. |
| **4** | **Baja** | Incidente localizado sin afectación a procesos clave y no detiene la operación. |

---

## 2. Guías de Documentación

### A. Documentación en Reasignación de Tickets (Matriz ASE)

En caso de reasignación de un ticket, el equipo debe documentar la matriz de reasignación **"ASE"** en la herramienta. 

> **Mejor práctica:** Se recomienda contactar al equipo receptor por chat o teléfono para explicar el motivo de la reasignación. Una vez acordada, el ticket se enviará a la mesa de servicio, documentando todo el proceso en la herramienta.

#### Ejemplo de documentación ASE:
* **A (Actividades realizadas):** Se llevó a cabo la revisión de alerta de monitoreo y se emplearon las WI liberadas por el equipo de N2 wintel.
* **S (Siguientes pasos):** Revisar la accesibilidad/ administración del servidor.
* **E (Equipo a reasignar):** Windows

---

### B. Documentación en Pending y Actualización de Tickets (Matriz ADP)

En la actualización y seguimiento de tickets se debe tomar en consideración lo siguiente:
* El **Equipo resolutor/operativo** es el único responsable de mantener actualizada la matriz ADP de acuerdo al SLA del ticket *(recomendado como mejor práctica)*.
* Se debe adjuntar en la herramienta de ticketing la evidencia del seguimiento.

#### Ejemplo de Matriz de Documentación (ADP):
* **A (Actividad):** Se desbloqueó cuenta de usuario y se asignaron los privilegios requeridos a su rol.
* **D (Dependencia):** Se envía correo al usuario para validar el correcto acceso al aplicativo reportado.
* **P (Próxima actividad):** Se enviará un recordatorio el día de mañana a medio día para la validación y probable solución del ticket.

---

## 3. Formato Nota de Solución de Incidentes (Cualquier Prioridad)

Como parte de las mejores prácticas dentro del proceso de incidentes es importante estandarizar plantillas de documentación (estructura) para incrementar la calidad de la documentación en los tickets. Por lo cual será **mandatorio** que los tickets cuenten con las matrices de documentación descritas a continuación.

| Nombre del campo oficial<br>*(Plantilla de solución)* | Descripción de lo que se espera a nivel documentación |
| :--- | :--- |
| **Dispositivo / componente:** | Documentación del CI correcto y correspondiente a la falla. |
| **Síntoma:** | Indicar y describir de manera técnica los principales signos de las fallas reportadas en los diferentes CI's, sistemas de TI y/o usuarios finales. |
| **Impacto:** | Indicar y describir qué proceso de negocio se vio afectado y qué no se podía realizar a causa de la incidencia. |
| **Solución:** | Documentar la acción específica que se realizó para la recuperación del servicio. |
| **Causa:** | Indicar si dentro de las acciones realizadas en el incidente fue posible encontrar la causa del mismo; en caso contrario, también se debe documentar que no fue encontrada. |

---

## 4. Categorización de Resolución

Las categorías de resolución **no deben ser iguales a las categorías de apertura** y deben cumplir con lo siguiente:
* **Categorización operacional:** ¿Qué sucedió? (causa)
* **Categorización de producto:** ¿Dónde ocurrió? (equipo, aplicación, red, etc.)

*Esta clasificación ordenada permite analizar patrones y tomar decisiones preventivas.*

### Ejemplo de Categorización:

* **Categoría de resolución:**
  `FALLA / ERROR > CONFIGURACION > DISPOSITIVO`

* **Categoría de producto de resolución:**
  `COMUNICACIONES > ROUTER > VERSA (SD WAN) / TOTALPLAY`