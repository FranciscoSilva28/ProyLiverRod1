---
description: Cierre de sesión — tests, actualizar CLAUDE.md y comandos de git
---

Cierra la sesión de trabajo de hoy. Notas del usuario (pueden venir vacías): $ARGUMENTS

1. Revisa qué cambió con `git status` y `git diff --stat`.
2. Corre `python -m pytest -q`. Si algo falla, avísame antes de seguir.
3. Actualiza CLAUDE.md:
   - "Estado actual y próximos pasos": marca lo terminado y agrega lo nuevo.
   - "Decisiones confirmadas" y "Pendientes bloqueantes" si algo cambió (incluye las notas del usuario).
   - No borres información vigente; sé conciso.
4. Verifica que no se vaya a subir `.env`, nada de `data/` ni archivos .xlsx/.ods/.parquet.
5. NO ejecutes git add/commit/push. Dame los comandos con un mensaje de commit claro en español.
6. Termina con un resumen de 3–5 líneas: qué se hizo, qué quedó pendiente y con qué empezar mañana.
