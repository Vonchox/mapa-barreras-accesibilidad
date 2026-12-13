from collections.abc import Callable
from typing import Protocol

from backend.modelos import Criterio, Estado, Reporte, Zona


class ErrorReporte(Exception):
    def __init__(self, codigo: str, mensaje: str, estado: int = 409):
        super().__init__(mensaje)
        self.codigo = codigo
        self.estado = estado


class FalloSimulado(Exception):
    """Interrumpe una fusión de demostración después de mover las observaciones."""


# SOLID (I): el catálogo depende de una interfaz de lectura de una sola operación.
class ConsultaReportes(Protocol):
    def listar(self, zona: Zona | None, estado: Estado | None) -> list[Reporte]: ...


# SOLID (L): las políticas ordenan cualquier reporte con el mismo contrato y desempate.
Orden = Callable[[Reporte], tuple[int, int]]


def por_prioridad(reporte: Reporte) -> tuple[int, int]:
    return (0 if reporte.impacto == "bloqueo" else 1), -reporte.id


def por_fecha(reporte: Reporte) -> tuple[int, int]:
    return -reporte.id, 0


# SOLID (O): el catálogo acepta políticas nuevas con el mismo contrato de orden.
ORDENES: dict[Criterio, Orden] = {"prioridad": por_prioridad, "recientes": por_fecha}


# SOLID (D): el orden y el acceso a datos se inyectan mediante contratos.
def listar_reportes(
    consulta: ConsultaReportes, zona: Zona | None, estado: Estado | None, ordenar: Orden
) -> list[Reporte]:
    return sorted(consulta.listar(zona, estado), key=ordenar)
