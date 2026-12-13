# Pruebas manuales del mapa

Levanta el sistema con `docker compose up -d --build --wait` y abre el [mapa local](http://127.0.0.1:8082/).

| Rol | Usuario | Contraseña de demostración |
| --- | --- | --- |
| Estudiante | `estudiante` | `estudiante-demo` |
| Mantenimiento | `mantenimiento` | `mantenimiento-demo` |

Para repetir la fusión si los ejemplos ya están cerrados, crea dos reportes en **Biblioteca** de tipo **Ascensor**, con una observación distinta en cada uno.

## En el navegador

| Caso | Pasos | Resultado esperado |
| --- | --- | --- |
| M01 · Plano y filtros | Selecciona **Biblioteca**, abre **Ver lista** y pulsa **Quitar filtro de zona**. Repite la selección con `Tab` y `Enter`. | El plano marca la zona elegida, solo aparecen sus reportes y al quitar el filtro vuelve el listado del campus. |
| M02 · Inicio de sesión | Sin sesión, pulsa **Reportar una barrera**. Intenta entrar con una contraseña incorrecta y luego con la del estudiante. | Aparece el mensaje de rechazo. Con la contraseña correcta se abre el formulario y se conserva la zona seleccionada. |
| M03 · Registro y permisos | Como estudiante, registra un reporte de Biblioteca y abre su detalle. | Aparecen el ID, la observación y el evento de registro. Las acciones de fusión y resolución están reservadas al rol de mantenimiento. |
| M04 · Fusión | Cambia a mantenimiento. Abre el duplicado, elige **Fusionar duplicado**, selecciona el principal y escribe el motivo. | El principal muestra las dos observaciones con su ID de origen y el evento de fusión. Desde el filtro **Fusionados**, el duplicado enlaza al caso principal. |
| M05 · Resolución | Desde el principal, elige **Marcar como resuelto** y escribe cómo se atendió la barrera. Abre el historial. | El filtro cambia a **Resueltos**. El contador de reportes abiertos de la zona baja y la nota aparece en el historial. |
| M06 · Persistencia | Anota el ID del principal, ejecuta `docker compose restart api` y vuelve a buscarlo en **Resueltos** cuando la API esté lista. | La ficha conserva las observaciones y los eventos de fusión y resolución. |

En la ejecución manual se verificaron la selección de Biblioteca con `Enter`, las credenciales inválidas y válidas, el registro como estudiante, la fusión del reporte `#9` en el `#1`, la resolución del principal, el enlace desde el duplicado y el cierre del diálogo con `Escape`. Los identificadores son de la instancia aislada de pruebas.

## En Postman, solicitud por solicitud

Prepara las solicitudes con **New → HTTP** y usa `http://127.0.0.1:8082` como URL base.

1. Envía `GET /health`. La respuesta esperada es `200` con `{"estado":"ok"}`.
2. Envía `POST /token` con **Body → x-www-form-urlencoded** y los campos `username` y `password` de mantenimiento. Copia el `access_token` en **Authorization → Bearer Token** de las solicitudes protegidas.
3. Envía `GET /api/reportes?zona=biblioteca&estado=abierto` y toma dos IDs de la misma categoría. Designa uno como origen y el otro como destino.
4. Envía `POST /api/reportes/ID_ORIGEN/fusion` con **Body → raw → JSON**. Usa el ID real como `destino_id` y escribe un `motivo`. Con la cabecera `X-Demo-Fallar: true`, espera `500` con `FALLO_SIMULADO`. Consulta ambos casos con `GET /api/reportes/ID`: cada uno debe conservar su estado y su observación original.

   ```json
   {
     "destino_id": 1,
     "motivo": "Las dos observaciones describen la misma barrera."
   }
   ```

5. Repite la fusión quitando `X-Demo-Fallar`. Espera `200` y guarda el `X-Trace-Id` de la respuesta. Consulta el destino y comprueba las observaciones y el evento de fusión.
6. Busca el identificador en **Explore → Tempo** en [Grafana](http://127.0.0.1:3082/) y en `docker compose logs --tail 40 api`. En **Explore → Prometheus**, ejecuta `mapa_fusiones_total` para mostrar los resultados acumulados.

## Colección automatizada de Postman

En Postman Desktop, importa [MapaAccesibilidad.postman_collection.json](MapaAccesibilidad.postman_collection.json), abre **Run collection** y ejecuta la colección completa en orden. Usa las credenciales de demostración, crea sus propios reportes y guarda los tokens e identificadores durante la ejecución. En **Variables** puedes cambiar `baseUrl`.

También puedes ejecutar esa misma colección desde la terminal:

```powershell
npx --yes newman@6.2.2 run pruebas/MapaAccesibilidad.postman_collection.json --bail failure
```

**Resultado con Newman 6.2.2:** 28 solicitudes y 53 aserciones aprobadas, con 0 fallos. La ejecución comprobó que el `500` simulado revierte la fusión y que dos solicitudes concurrentes producen un `200` y un `409`.
