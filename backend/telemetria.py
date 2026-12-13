import json
import logging
import os
from datetime import UTC, datetime
from time import perf_counter

from fastapi import FastAPI, Request, Response
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.exporter.prometheus import PrometheusMetricReader
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter, SimpleSpanProcessor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest


logger = logging.getLogger("mapa.solicitudes")
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
    logger.setLevel(logging.INFO)
    logger.propagate = False


class Telemetria:
    def __init__(self):
        recurso = Resource.create({"service.name": "mapa-accesibilidad"})
        self.trazas = TracerProvider(resource=recurso, shutdown_on_exit=False)
        endpoint = os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
        if endpoint:
            self.trazas.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, timeout=3), schedule_delay_millis=500)
            )
        elif os.getenv("MAPA_TRAZAS_CONSOLA") == "1":
            self.trazas.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
        self.tracer = self.trazas.get_tracer("mapa-accesibilidad")
        self.metricas = MeterProvider(
            resource=recurso, metric_readers=[PrometheusMetricReader()], shutdown_on_exit=False
        )
        meter = self.metricas.get_meter("mapa-accesibilidad")
        self.solicitudes = meter.create_counter("mapa_solicitudes", description="Solicitudes HTTP atendidas")
        self.duracion = meter.create_histogram("mapa_respuesta", unit="s", description="Duración de solicitudes HTTP")
        self.fusiones = meter.create_counter("mapa_fusiones", description="Intentos de fusionar reportes")

    def cerrar(self) -> None:
        self.trazas.shutdown()
        self.metricas.shutdown()


def instalar_telemetria(app: FastAPI) -> None:
    @app.get("/metrics", include_in_schema=False)
    def metricas() -> Response:
        return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})

    @app.middleware("http")
    async def observar(request: Request, call_next):
        if not (request.url.path.startswith("/api/") or request.url.path == "/token"):
            return await call_next(request)
        telemetria: Telemetria = request.app.state.telemetria
        inicio = perf_counter()
        metodo = request.method
        estado = 500
        with telemetria.tracer.start_as_current_span(metodo, kind=trace.SpanKind.SERVER) as span:
            trace_id = f"{span.get_span_context().trace_id:032x}"
            try:
                respuesta = await call_next(request)
                estado = respuesta.status_code
                respuesta.headers["X-Trace-Id"] = trace_id
                return respuesta
            finally:
                ruta = getattr(request.scope.get("route"), "path", "sin_ruta")
                lapso = perf_counter() - inicio
                atributos = {"metodo": metodo, "ruta": ruta, "estado": str(estado)}
                telemetria.solicitudes.add(1, atributos)
                telemetria.duracion.record(lapso, atributos)
                if ruta == "/api/reportes/{reporte_id}/fusion":
                    telemetria.fusiones.add(1, {"estado": str(estado)})
                span.update_name(f"{metodo} {ruta}")
                span.set_attributes({"http.route": ruta, "http.response.status_code": estado})
                if estado >= 500:
                    span.set_status(trace.Status(trace.StatusCode.ERROR))
                nivel = logging.ERROR if estado >= 500 else logging.WARNING if estado >= 400 else logging.INFO
                logger.log(nivel, json.dumps({
                    "evento": "solicitud_http", "nivel": logging.getLevelName(nivel),
                    "fecha": datetime.now(UTC).isoformat(), "metodo": metodo, "ruta": ruta,
                    "estado": estado, "duracion_ms": round(lapso * 1000, 2), "trace_id": trace_id,
                    "error": getattr(request.state, "codigo_error", None),
                }, ensure_ascii=False))
