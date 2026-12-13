"""Escenarios reproducibles de la defensa. Usa una API local en modo demo."""

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def exigir(condicion, mensaje):
    if not condicion:
        raise RuntimeError(mensaje)


class Cliente:
    def __init__(self, base):
        self.base = base.rstrip("/")

    def solicitud(self, ruta, datos=None, *, token=None, cabeceras=None, formulario=False):
        headers = dict(cabeceras or {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        body = None
        if datos is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded" if formulario else "application/json"
            body = (urlencode(datos) if formulario else json.dumps(datos)).encode()
        req = Request(self.base + ruta, data=body, headers=headers)
        try:
            respuesta = urlopen(req, timeout=10)
        except HTTPError as error:
            respuesta = error
        with respuesta:
            contenido = respuesta.read().decode()
            if respuesta.headers.get_content_type() == "application/json":
                contenido = json.loads(contenido)
            return respuesta.status, contenido, respuesta.headers.get("X-Trace-Id")

    def esperar(self, codigo, ruta, *args, **kwargs):
        estado, respuesta, trace_id = self.solicitud(ruta, *args, **kwargs)
        exigir(estado == codigo, f"{ruta}: esperaba HTTP {codigo}, recibió HTTP {estado}: {respuesta}")
        return respuesta, trace_id

    def token(self, usuario):
        clave = os.getenv(f"MAPA_CLAVE_{usuario.upper()}", f"{usuario}-demo")
        respuesta, _ = self.esperar(200, "/token", {"username": usuario, "password": clave}, formulario=True)
        return respuesta["access_token"]

    def detalle(self, reporte_id):
        return self.esperar(200, f"/api/reportes/{reporte_id}")[0]


def ejecutar(cliente):
    estudiante = cliente.token("estudiante")
    mantenimiento = cliente.token("mantenimiento")
    base = {"zona": "laboratorios", "categoria": "rampa", "impacto": "dificultad"}

    def crear(titulo, **cambios):
        datos = dict(base, titulo=titulo, observacion="Observación de prueba para la defensa.")
        datos.update(cambios)
        reporte, _ = cliente.esperar(201, "/api/reportes", datos, token=estudiante)
        return reporte["id"]

    cliente.esperar(401, "/api/reportes", dict(base, titulo="Reporte sin sesión", observacion="Observación de prueba."))
    cliente.esperar(401, "/api/perfil", token="token-invalido")
    origen = crear("Paso bloqueado en la rampa del laboratorio", impacto="bloqueo")
    candidatos = [crear("Obstáculo junto a la rampa"), crear("Objeto sobre la rampa")]
    incompatible = crear("Ascensor de otra zona fuera de servicio", zona="bienestar", categoria="ascensor")
    ruta = f"/api/reportes/{origen}/fusion"
    datos = {"destino_id": candidatos[0], "motivo": "Se observó el mismo obstáculo en la rampa."}
    cliente.esperar(403, ruta, datos, token=estudiante)
    respuesta, _ = cliente.esperar(409, ruta, dict(datos, destino_id=incompatible), token=mantenimiento)
    exigir(respuesta["codigo"] == "NO_COINCIDE", "La base debe rechazar fusiones entre barreras distintas.")
    print("Autenticación y consistencia: 401 sin sesión, 403 sin rol, 409 para un caso incompatible.")

    simulado, trace_error = cliente.esperar(
        500, ruta, datos, token=mantenimiento, cabeceras={"X-Demo-Fallar": "true"}
    )
    exigir(simulado["codigo"] == "FALLO_SIMULADO", "El error debía originarse dentro de la transacción.")
    origen_revertido = cliente.detalle(origen)
    destino_revertido = cliente.detalle(candidatos[0])
    exigir(origen_revertido["estado"] == "abierto", "El origen se cerró pese al fallo.")
    exigir(origen_revertido["notas"][0]["reporte_original"] == origen, "La nota del origen no regresó.")
    exigir(destino_revertido["observaciones"] == 1, "El destino conservó un cambio parcial.")
    print(f"Atomicidad: el fallo dejó los dos reportes intactos. Traza del 500: {trace_error}")

    inicio = Barrier(2, timeout=5)

    def competir(destino):
        inicio.wait()
        return cliente.solicitud(ruta, dict(datos, destino_id=destino), token=mantenimiento)

    with ThreadPoolExecutor(max_workers=2) as hilos:
        resultados = list(hilos.map(competir, candidatos))
    exigir(sorted(item[0] for item in resultados) == [200, 409], f"Conflicto de concurrencia: {resultados}")
    resultado, trace_id = next((cuerpo, traza) for estado, cuerpo, traza in resultados if estado == 200)
    ganador = resultado["id"]
    perdedor = next(candidato for candidato in candidatos if candidato != ganador)
    principal = cliente.detalle(ganador)
    alias = cliente.detalle(origen)
    exigir(principal["impacto"] == "bloqueo", "Se perdió la prioridad del reporte fusionado.")
    exigir({nota["reporte_original"] for nota in principal["notas"]} == {origen, ganador}, "Las notas no conservan su origen.")
    exigir(alias["estado"] == "fusionado" and alias["fusionado_en"] == ganador, "No se guardó el vínculo al caso principal.")
    exigir(cliente.detalle(perdedor)["observaciones"] == 1, "El segundo destino recibió cambios parciales.")
    exigir(trace_id and len(trace_id) == 32, "La fusión exitosa no devolvió su trace_id.")
    print(f"Aislamiento: dos fusiones simultáneas devolvieron 200 y 409. Principal #{ganador}. Traza: {trace_id}")

    cliente.esperar(200, f"/api/reportes/{ganador}/resolucion", {"nota": "Mantenimiento despejó la rampa."}, token=mantenimiento)
    cliente.esperar(409, f"/api/reportes/{ganador}/resolucion", {"nota": "Intento duplicado de resolución."}, token=mantenimiento)
    verificar(cliente, ganador)
    metricas, _ = cliente.esperar(200, "/metrics")
    for metrica in ("mapa_solicitudes_total", "mapa_fusiones_total", "mapa_respuesta_seconds_bucket"):
        exigir(metrica in metricas, f"No se encontró la métrica {metrica}.")
    print(f"Observabilidad: métricas, trazas y códigos HTTP verificados. Reinicia la API y ejecuta --verificar {ganador}.")


def verificar(cliente, reporte_id):
    detalle = cliente.detalle(reporte_id)
    exigir(detalle["estado"] == "resuelto", "La resolución no está guardada.")
    exigir(detalle["observaciones"] >= 2, "Faltan observaciones en el caso principal.")
    exigir({evento["accion"] for evento in detalle["historial"]} >= {"fusionado", "resuelto"}, "Falta historial.")
    print(f"Caso #{reporte_id} resuelto, con observaciones e historial de fusión y resolución.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8082")
    parser.add_argument("--verificar", type=int, metavar="REPORTE")
    args = parser.parse_args()
    cliente = Cliente(args.url)
    if args.verificar is None:
        ejecutar(cliente)
    else:
        verificar(cliente, args.verificar)
