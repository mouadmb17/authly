# Soporte ODRL del motor (odrl-evaluator 0.6.0)

Comprobado ejecutando políticas contra el motor.

| Característica | Soporte |
|---|---|
| Permission / Prohibition | Sí |
| Operadores eq, neq, lt, lteq, gt, gteq, isAnyOf, isNoneOf | Sí |
| Operador isA | Lo soporta el motor, pero AUTHLY todavía no lo ofrece en las reglas |
| Restricciones lógicas and, or, xone, andSequence | Sí |
| Jerarquía de acciones `includedIn` (`use` cubre `read`) | Sí |
| `odrl:conflict` | No: AUTHLY aplica prohibit-overrides |
| Duties / obligations | No |
| Refinements | No |
| Operandos izquierdos desconocidos | Siempre no cumplidos |
| Valor de contexto ausente | Restricción no cumplida |
| Contexto ausente exigido por una regla aplicable | AUTHLY deniega con `MISSING_CONTEXT` antes de consultar al motor |

Notas:
- `dateTime` se toma de `temp:currentTime dct:issued` del estado del mundo.
- El resto de operandos (purpose, spatial, device, payAmount…) se leen de `sotw:context` (`https://w3id.org/force/sotw#`), un valor por operando.
- Una prohibición con solo restricción (sin acción) afecta a todas las acciones.
- Una prohibición cuyo operando falta en la petición no se activaría en el motor; por eso AUTHLY comprueba antes que estén presentes los datos de contexto que exigen las reglas aplicables.
- Latencia: 0,7–1,8 s por evaluación (razonamiento N3).

## Por qué este motor

Frente a otras opciones ODRL (implementaciones académicas sin mantenimiento o validadores solo sintácticos), ODRL Evaluator está publicado en npm, se mantiene activamente (proyecto FORCE, Universidad de Gante) y devuelve un informe de cumplimiento en RDF con las premisas de cada regla, lo que permite explicar cada decisión sin inventar justificaciones.
