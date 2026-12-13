# Mapa de barreras de accesibilidad

El sistema permite consultar y reportar obstáculos de accesibilidad en un campus, como rampas obstruidas, ascensores fuera de servicio o señalización difícil de encontrar. Mantenimiento puede reunir observaciones de una misma barrera en un caso principal y dejar un historial de su resolución.

El plano representa un campus ficticio con seis zonas. Las observaciones son de texto. La interfaz funciona en el navegador, y la API también puede demostrarse en Swagger UI.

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
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8082 --no-access-log
```

Esta modalidad conserva SQLite en `datos/mapa.db`, muestra los logs y las trazas en consola y publica las métricas en `/metrics`.

## Demostración en vivo

1. **2 minutos.** Explica el problema y los tres perfiles. Muestra `compose.yaml`, levanta el sistema y comprueba el estado de los contenedores.
2. **4 minutos.** En el plano, filtra **Biblioteca**. Entra como estudiante, registra una barrera y muestra el historial. Cambia a mantenimiento y fusiona uno de los dos reportes de ascensor de la biblioteca con el otro.
3. **4 minutos.** En otra terminal ejecuta `python scripts/demostracion.py`. El script verifica el inicio de sesión, los rechazos `401` y `403`, el conflicto `409` con un caso incompatible, la reversión tras un fallo `500` y dos fusiones simultáneas que terminan en `200` y `409`. También resuelve el reporte principal y comprueba su historial. Para mostrar durabilidad, reinicia la API y verifica el ID que imprimió el script:

   ```powershell
   docker compose restart api
   docker compose ps
   # Reemplaza 7 por el ID que produjo el script. Espera a que la API esté healthy.
   python scripts/demostracion.py --verificar 7
   ```

4. **3 minutos.** Muestra los registros con `docker compose logs --tail 30 api`. En Grafana, usa **Explore → Prometheus** y ejecuta `mapa_fusiones_total` o `mapa_solicitudes_total`. La latencia se registra en `mapa_respuesta_seconds_bucket`. En **Explore → Tempo**, busca el `trace_id` impreso por el script o devuelto en `X-Trace-Id`. La traza contiene el span HTTP y `sqlite.fusionar`; el log de la solicitud incluye el mismo identificador. Espera unos segundos después de ejecutar la operación para que llegue la telemetría.
5. **2 minutos.** Abre los módulos de la tabla siguiente y explica SOLID, la transacción y el motivo para usar SQLite y Docker.

El encabezado `X-Demo-Fallar: true` activa el fallo controlado en la ruta de fusión cuando el modo demo está activo y la solicitud tiene rol de mantenimiento. El fallo ocurre inmediatamente después de mover las observaciones, antes de cerrar el origen. Las demás rutas siguen su flujo habitual.

## Código para la defensa

| Tema | Dónde verlo | Qué explicar |
| --- | --- | --- |
| S | `app/base_datos.py` | El repositorio persiste reportes. Los endpoints se encargan de HTTP y los criterios de orden viven en el catálogo. |
| O | `app/catalogo.py` | `listar_reportes` admite nuevas políticas de orden sin cambiar su lógica. |
| L | `app/catalogo.py` | `por_prioridad` y `por_fecha` respetan el mismo contrato y pueden sustituirse en la operación de listado. |
| I | `app/catalogo.py` | `ConsultaReportes` expone solo la lectura que necesita el listado. |
| D | `app/catalogo.py` y `app/main.py` | El listado recibe un objeto que cumple `ConsultaReportes` y una función de orden. La ruta proporciona las dependencias. |
| ACID | `app/base_datos.py` y `app/esquema.sql` | `BEGIN IMMEDIATE` protege la lectura y escritura de la fusión; la transacción agrupa las observaciones, los estados y el historial. Las claves foráneas y las restricciones conservan la consistencia. SQLite usa WAL y confirmaciones síncronas, y Docker conserva el archivo en un volumen. |
| Autenticación | `app/autenticacion.py` | Contraseñas con Argon2, tokens JWT con expiración y acceso de mantenimiento protegido por rol. |
| Excepciones | `app/catalogo.py` y `app/main.py` | Los errores de negocio y persistencia se traducen en respuestas HTTP; la transacción revierte todos los cambios cuando algo falla. |
| Observabilidad | `app/telemetria.py` e `infra/` | Logs JSON, métricas de Prometheus y trazas de OpenTelemetry en Tempo. |

La interfaz está en `app/web/`. Para el entregable, sube esta carpeta a usubn repositorio de GitHub y entrega su enlace en la plataforma de la universidad.

La implementación retoma el flujo de tokens JWT de los ejemplos de autenticación, las transacciones SQLite de las prácticas de ACID y la correlación entre logs y trazas de la práctica de observabilidad. Prometheus añade las métricas de la aplicación que pide el examen.
