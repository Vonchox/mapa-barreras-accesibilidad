import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Path as ParametroRuta, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles

from backend.autenticacion import Autenticacion, Operador, Usuario
from backend.base_datos import RepositorioReportes
from backend.catalogo import ErrorReporte, FalloSimulado, ORDENES, listar_reportes
from backend.modelos import Criterio, Detalle, Estado, Fusion, NuevoReporte, Perfil, Reporte, Resolucion, Token, Zona
from backend.telemetria import Telemetria, instalar_telemetria


WEB = Path(__file__).resolve().parent.parent / "frontend"
IdRuta = Annotated[int, ParametroRuta(gt=0, le=9_223_372_036_854_775_807)]


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    demo = os.getenv("MAPA_DEMO") == "1"
    autenticacion = Autenticacion(demo)
    telemetria = Telemetria()
    try:
        repositorio = RepositorioReportes(Path(os.getenv("MAPA_DB", "datos/mapa.db")), telemetria.tracer)
        repositorio.iniciar(demo)
        app.state.repositorio = repositorio
        app.state.autenticacion = autenticacion
        app.state.telemetria = telemetria
        app.state.demo = demo
        yield
    finally:
        telemetria.cerrar()


app = FastAPI(title="Mapa de barreras de accesibilidad", version="1.0.0", lifespan=ciclo_de_vida)
app.mount("/estaticos", StaticFiles(directory=WEB), name="estaticos")
instalar_telemetria(app)


def repositorio(request: Request) -> RepositorioReportes:
    return request.app.state.repositorio


Repositorio = Annotated[RepositorioReportes, Depends(repositorio)]


def respuesta_error(request: Request, codigo: str, mensaje: str, estado: int) -> JSONResponse:
    request.state.codigo_error = codigo
    return JSONResponse({"codigo": codigo, "detail": mensaje}, status_code=estado)


@app.exception_handler(ErrorReporte)
async def error_reporte(request: Request, error: ErrorReporte) -> JSONResponse:
    return respuesta_error(request, error.codigo, str(error), error.estado)


@app.exception_handler(FalloSimulado)
async def fallo_demo(request: Request, error: FalloSimulado) -> JSONResponse:
    return respuesta_error(request, "FALLO_SIMULADO", str(error), 500)


@app.exception_handler(sqlite3.Error)
async def error_persistencia(request: Request, error: sqlite3.Error) -> JSONResponse:
    if getattr(error, "sqlite_errorcode", 0) & 0xFF == sqlite3.SQLITE_BUSY:
        return respuesta_error(request, "BASE_OCUPADA", "La base está ocupada. Intenta nuevamente.", 503)
    return respuesta_error(request, "ERROR_PERSISTENCIA", "No se pudo completar la operación.", 500)


@app.get("/", include_in_schema=False)
def inicio():
    return FileResponse(WEB / "index.html")


@app.get("/health", tags=["Sistema"])
def salud(repo: Repositorio) -> dict[str, str]:
    with repo.conexion() as conexion:
        conexion.execute("SELECT id FROM reportes LIMIT 1").fetchone()
    return {"estado": "ok"}


@app.post("/token", tags=["Autenticación"])
def iniciar_sesion(request: Request, datos: Annotated[OAuth2PasswordRequestForm, Depends()]) -> Token:
    return request.app.state.autenticacion.iniciar_sesion(datos.username, datos.password)


@app.get("/api/perfil", tags=["Autenticación"])
def perfil(usuario: Usuario) -> Perfil:
    return usuario


@app.get("/api/reportes", tags=["Reportes"])
def reportes(
    repo: Repositorio, zona: Zona | None = None, estado: Estado | None = None, criterio: Criterio = "prioridad"
) -> list[Reporte]:
    return listar_reportes(repo, zona, estado, ORDENES[criterio])


@app.get("/api/reportes/{reporte_id}", tags=["Reportes"])
def detalle(reporte_id: IdRuta, repo: Repositorio) -> Detalle:
    return repo.detalle(reporte_id)


@app.post("/api/reportes", status_code=201, tags=["Reportes"])
def crear(datos: NuevoReporte, usuario: Usuario, repo: Repositorio) -> Reporte:
    return repo.crear(datos, usuario.usuario)


@app.post("/api/reportes/{reporte_id}/fusion", tags=["Mantenimiento"])
def fusionar(
    reporte_id: IdRuta, datos: Fusion, usuario: Operador, repo: Repositorio, request: Request,
    fallo_demo: Annotated[bool, Header(alias="X-Demo-Fallar")] = False,
) -> Reporte:
    if fallo_demo and not request.app.state.demo:
        raise HTTPException(403, "La simulación está disponible en modo de demostración.")
    return repo.fusionar(reporte_id, datos, usuario.usuario, simular_fallo=fallo_demo)


@app.post("/api/reportes/{reporte_id}/resolucion", tags=["Mantenimiento"])
def resolver(reporte_id: IdRuta, datos: Resolucion, usuario: Operador, repo: Repositorio) -> Reporte:
    return repo.resolver(reporte_id, datos.nota, usuario.usuario)
