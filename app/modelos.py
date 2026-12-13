from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


Zona = Literal["entrada", "biblioteca", "aulas", "patio", "laboratorios", "bienestar"]
Categoria = Literal["ascensor", "rampa", "paso", "senalizacion", "otro"]
Impacto = Literal["bloqueo", "dificultad"]
Estado = Literal["abierto", "resuelto", "fusionado"]
Criterio = Literal["prioridad", "recientes"]
Id = Annotated[int, Field(gt=0, le=9_223_372_036_854_775_807)]
Nota = Annotated[str, Field(min_length=8, max_length=500)]


class Entrada(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class NuevoReporte(Entrada):
    zona: Zona
    categoria: Categoria
    impacto: Impacto
    titulo: Annotated[str, Field(min_length=5, max_length=100)]
    observacion: Nota


class Fusion(Entrada):
    destino_id: Id
    motivo: Nota


class Resolucion(Entrada):
    nota: Nota


class Reporte(BaseModel):
    id: int
    zona: Zona
    categoria: Categoria
    impacto: Impacto
    titulo: str
    estado: Estado
    fusionado_en: int | None
    creado_en: str
    observaciones: int


class Observacion(BaseModel):
    reporte_original: int
    texto: str
    creada_en: str


class Evento(BaseModel):
    accion: Literal["creado", "fusionado", "resuelto"]
    reporte_id: int
    destino_id: int | None
    nota: str
    creado_en: str


class Detalle(Reporte):
    notas: list[Observacion]
    historial: list[Evento]


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class Perfil(BaseModel):
    usuario: str
    rol: Literal["estudiante", "mantenimiento"]
