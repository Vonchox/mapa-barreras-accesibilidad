# Mapa de barreras de accesibilidad

El sistema permite consultar y reportar obstáculos de accesibilidad en un campus, como rampas obstruidas, ascensores fuera de servicio o señalización difícil de encontrar. Mantenimiento puede reunir observaciones de una misma barrera en un caso principal y dejar un historial de su resolución.

El plano representa un campus ficticio con seis zonas. Las observaciones son de texto. La interfaz funciona en el navegador, y la API también puede demostrarse en Swagger UI.

## Estructura del proyecto

| Carpeta | Contenido |
| --- | --- |
| `backend/` | API de FastAPI, autenticación, persistencia con SQLite y telemetría. |
| `frontend/` | Interfaz del mapa con HTML, CSS y JavaScript. |
| `infra/` | Configuración de Tempo, Prometheus y Grafana. |
| `pruebas/` | Colección de Postman y guía de pruebas manuales. |
| `scripts/` | Demostración de la API desde la terminal. |

FastAPI sirve la interfaz y la API desde el mismo servicio de Docker Compose.

## Requisitos funcionales

| Usuario | Funciones |
| --- | --- |
| Visitante | Consultar el plano, filtrar por zona o estado, ordenar por impacto o fecha y abrir el historial de un reporte. |
| Estudiante | Iniciar sesión y registrar una barrera con ubicación, categoría, impacto y observación. |
| Mantenimiento | Iniciar sesión, fusionar reportes abiertos de la misma zona y categoría, y resolver un caso dejando una nota. |

Al fusionar, las observaciones conservan el ID de su reporte original. El duplicado enlaza al caso principal, que conserva el impacto más alto. Dos solicitudes simultáneas sobre el mismo duplicado producen una fusión y un conflicto.

## Ejecutar con Docker

Desde esta carpeta, con Docker Desktop o Docker Engine y Compose activos:

```powershell
docker compose up -d --build
docker compose ps
```

| Servicio | Dirección local |
| --- | --- |
| Interfaz | [http://127.0.0.1:8082](http://127.0.0.1:8082) |
| Swagger UI | [http://127.0.0.1:8082/docs](http://127.0.0.1:8082/docs) |
| Métricas | [http://127.0.0.1:8082/metrics](http://127.0.0.1:8082/metrics) |
| Grafana | [http://127.0.0.1:3082](http://127.0.0.1:3082) |

Compose activa el modo de demostración, carga cuatro reportes de ejemplo una vez y guarda los datos en el volumen `reportes`. Los servicios publicados escuchan en localhost.

| Usuario | Contraseña de demostración |
| --- | --- |
| `estudiante` | `estudiante-demo` |
| `mantenimiento` | `mantenimiento-demo` |
| `admin` de Grafana | `admin` |

Puedes iniciar sesión desde la interfaz o con **Authorize** en Swagger UI. Cambia a mantenimiento para fusionar y resolver. Para ensayar la defensa sin depender de los recursos web de Swagger, usa la interfaz principal y el script de demostración.

Para usar datos propios, establece `MAPA_DEMO=0` y configura `MAPA_CLAVE_JWT` con al menos 32 caracteres, `MAPA_CLAVE_ESTUDIANTE`, `MAPA_CLAVE_MANTENIMIENTO` y `MAPA_GRAFANA_CLAVE` en las variables de entorno o en `.env`. Usa un volumen nuevo si quieres empezar con una base vacía.

## Ejecutar en Windows sin Docker

Con Python 3.12 o posterior, abre PowerShell en esta carpeta:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:MAPA_DEMO = '1'
$env:MAPA_TRAZAS_CONSOLA = '1'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --port 8082 --no-access-log
```

Esta modalidad conserva SQLite en `datos/mapa.db`, muestra los logs y las trazas en consola y publica las métricas en `/metrics`.

## Demostración en vivo

1. **2 minutos.** Explica el problema y los tres perfiles. Muestra `compose.yaml`, levanta el sistema y comprueba el estado de los contenedores.
2. **4 minutos.** En el plano, filtra **Biblioteca**. Entra como estudiante, registra una barrera y muestra el historial. Cambia a mantenimiento y fusiona uno de los dos reportes de ascensor de la biblioteca con el otro.
3. **4 minutos.** Importa la [colección de Postman](pruebas/MapaAccesibilidad.postman_collection.json) y ejecútala con **Run collection**. La colección comprueba los rechazos de acceso, la reversión tras un fallo `500` y dos fusiones simultáneas con respuestas `200` y `409`. También resuelve el caso principal y muestra su ID y la traza en la consola. Para demostrar durabilidad, reinicia la API y consulta ese mismo ID.

   ```powershell
   docker compose restart api
   docker compose ps
   # Reemplaza 7 por el ID de la ejecución. Espera a que la API esté healthy.
   python scripts/demostracion.py --verificar 7
   ```

4. **3 minutos.** Muestra los registros con `docker compose logs --tail 30 api`. En Grafana, usa **Explore → Prometheus** y ejecuta `mapa_fusiones_total` o `mapa_solicitudes_total`. La latencia se registra en `mapa_respuesta_seconds_bucket`. En **Explore → Tempo**, busca el `trace_id` impreso por la colección o devuelto en `X-Trace-Id`. La traza contiene el span HTTP y `sqlite.fusionar`. El log de la solicitud incluye el mismo identificador. Espera unos segundos después de ejecutar la operación para que llegue la telemetría.
5. **2 minutos.** Abre los módulos de la tabla siguiente y explica SOLID, la transacción y el motivo para usar SQLite y Docker.

El encabezado `X-Demo-Fallar: true` activa el fallo controlado en la ruta de fusión cuando el modo demo está activo y la solicitud tiene rol de mantenimiento. El fallo ocurre inmediatamente después de mover las observaciones, antes de cerrar el origen. Las demás rutas siguen su flujo habitual.

La [guía de pruebas manuales](pruebas/manuales.md) incluye los pasos y los resultados esperados en el navegador y en Postman. El comando `python scripts/demostracion.py` permite repetir la demostración desde una terminal con Python.

## Código para la defensa

| Tema | Dónde verlo | Qué explicar |
| --- | --- | --- |
| S | `backend/base_datos.py` | El repositorio persiste reportes. Los endpoints se encargan de HTTP y los criterios de orden viven en el catálogo. |
| O | `backend/catalogo.py` | `listar_reportes` admite nuevas políticas de orden sin cambiar su lógica. |
| L | `backend/catalogo.py` | `por_prioridad` y `por_fecha` respetan el mismo contrato y pueden sustituirse en la operación de listado. |
| I | `backend/catalogo.py` | `ConsultaReportes` expone solo la lectura que necesita el listado. |
| D | `backend/catalogo.py` y `backend/main.py` | El listado recibe un objeto que cumple `ConsultaReportes` y una función de orden. La ruta proporciona las dependencias. |
| ACID | `backend/base_datos.py` y `backend/esquema.sql` | `BEGIN IMMEDIATE` protege la lectura y escritura, y la transacción agrupa las observaciones, los estados y el historial. Las claves foráneas y las restricciones conservan la consistencia. SQLite usa WAL y confirmaciones síncronas, y Docker conserva el archivo en un volumen. |
| Autenticación | `backend/autenticacion.py` | Contraseñas con Argon2, tokens JWT con expiración y acceso de mantenimiento protegido por rol. |
| Excepciones | `backend/catalogo.py` y `backend/main.py` | Los errores se traducen en respuestas HTTP. La transacción revierte todos los cambios cuando algo falla. |
| Observabilidad | `backend/telemetria.py` e `infra/` | Logs JSON, métricas de Prometheus y trazas de OpenTelemetry en Tempo. |

La portada adapta la paleta azul y amarilla, los titulares grandes y los espacios amplios de la referencia al plano interactivo del campus. [Whitepace — SaaS Landing Page, Figma Community](https://www.figma.com/proto/UDbbaHpWUdfUoxryGSyrdV/Whitepace---SaaS-Landing-Page--Community-?node-id=9-100)

La implementación retoma el flujo de tokens JWT de los ejemplos de autenticación, las transacciones SQLite de las prácticas de ACID y la correlación entre logs y trazas de la práctica de observabilidad. Prometheus añade las métricas de la aplicación que pide el examen.
