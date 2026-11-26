# Arquitectura

```
Navegador (web/)  ──HTTP──>  AUTHLY (Python, authly/server.py)  ──HTTP──>  odrl-engine (Node.js)
                                 │                                          └─ odrl-evaluator 0.6.0 + EYE-js
                                 └─ SQLite: objects (versionados) + events (solo inserción)
```

| Módulo | Función |
|---|---|
| `authly/odrl.py` | Compila los datos a ODRL (Turtle), construye la petición y el estado del mundo, interpreta el informe |
| `authly/engine.py` | Cliente HTTP del motor. Sin modo de respaldo |
| `authly/store.py` | Persistencia, validación, roles, versiones (409), solicitudes, pruebas |
| `authly/server.py` | API REST, sesión, cabeceras de seguridad (CSP) |
| `odrl-engine/server.js` | `GET /health`, `POST /evaluate` sobre ODRL Evaluator |

## Traducción a ODRL

- Asignación (persona × rol × recurso) → una `odrl:Permission` por acción del rol (`assignee`, `target`, `action`).
- Caducidad → `odrl:Constraint` `dateTime lt <fecha>`.
- Regla de tipo restricción → constraint añadida a los permisos afectados.
- Regla de tipo prohibición → `odrl:Prohibition` por recurso afectado.
- Contexto (finalidad, ubicación, dispositivo, importe) → `sotw:context` de la petición; fecha → `temp:currentTime dct:issued`.

## Decisión

El motor devuelve el estado de activación de cada regla. AUTHLY aplica, como interpretación propia: prohibición activa → deny; permiso activo → allow; nada → deny por defecto.
