# AUTHLY

Consola de autorización para Northwind Technologies basada en **ODRL 2.2** (W3C). Las decisiones de acceso las calcula un motor ODRL real, [ODRL Evaluator](https://github.com/odrl-force/ODRL-Evaluator) (odrl-force, `odrl-evaluator` 0.6.0, razonador EYE-js). AUTHLY no simula decisiones: si el motor no está disponible, la evaluación falla con 503 y no se registra ninguna decisión.

## Cómo funciona

1. Personas, recursos, roles, asignaciones y reglas se guardan en SQLite (`authly.db`).
2. Para cada petición, AUTHLY compila una política `odrl:Set` en Turtle, una petición ODRL y un estado del mundo (fecha actual).
3. El servicio `odrl-engine` (Node.js) ejecuta ODRL Evaluator y devuelve el informe de cumplimiento (reglas activas/inactivas y premisas).
4. AUTHLY decide a partir de ese informe: prevalece la prohibición (`odrl:conflict odrl:prohibit`) y, sin permisos activos, se deniega. Esto se muestra en la app como interpretación de AUTHLY.

## Arranque en Windows

Requisitos: [Node.js LTS](https://nodejs.org) y [Python 3.11+](https://www.python.org/downloads/).

Terminal 1, el motor ODRL:

```powershell
cd odrl-engine
npm install
npm start
```

Terminal 2, la aplicación:

```powershell
py run.py
```

Abre http://127.0.0.1:8000. Comprueba el motor en http://127.0.0.1:8181/health.

## Cuentas

En local puedes cambiar de cuenta desde el menú de usuario (arriba a la derecha):

| Cuenta | Rol | Permisos |
|---|---|---|
| Lucía Vega | admin | Todo, incluida la revisión de solicitudes |
| Diego Torres | analyst | Evaluar, ejecutar pruebas, crear solicitudes |
| Nora Campos | viewer | Solo lectura |

Fuera de local: `AUTHLY_LOCAL_LOGIN=0` y `AUTHLY_TOKENS='{"<token>": {"id":"lucia","name":"Lucía Vega","role":"admin"}}'`.

## Pruebas

```powershell
py -m unittest -v
```

Incluye pruebas del compilador ODRL, de permisos y de concurrencia, y una prueba de integración que ejecuta los 20 casos del conjunto inicial contra el motor real (se omite si el motor está apagado).

## Variables de entorno

| Variable | Por defecto |
|---|---|
| `ODRL_ENGINE_URL` | `http://127.0.0.1:8181` |
| `ODRL_ENGINE_TIMEOUT` | `30` (segundos) |
| `AUTHLY_DB` | `./authly.db` |
| `HOST` / `PORT` | `127.0.0.1` / `8000` |
| `AUTHLY_LOCAL_LOGIN` | `1` |

## Docker

```bash
docker compose up --build
```

Define `AUTHLY_TOKENS` en el entorno antes de arrancar.

## API principal

- `GET /api/health`: estado de la app y del motor.
- `POST /api/evaluate`: `{person_id, resource_id, action, context:{purpose, spatial, device, payAmount, at}}`.
- `POST /api/tests/run`: ejecuta las pruebas contra el motor.
- `GET /api/odrl/policy.ttl`: política ODRL completa en Turtle.
- `POST /api/odrl/lab`: evalúa Turtle arbitrario (política, petición, estado del mundo).
- `GET/POST/PUT/DELETE /api/{people|resources|roles|grants|rules|tests}`.
- `POST /api/requests`, `POST /api/requests/{id}/review`.
- `GET /api/activity.csv`: registro de actividad (solo inserción).

## Limitaciones conocidas

Ver [docs/ODRL_SUPPORT.md](docs/ODRL_SUPPORT.md). En resumen: el motor no aplica `odrl:conflict`, ni deberes (duties), ni refinamientos, y cada evaluación tarda entre 0,7 y 1,8 s.
