import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from opentelemetry.trace import Tracer

from backend.catalogo import ErrorReporte, FalloSimulado
from backend.modelos import Detalle, Estado, Evento, Fusion, NuevoReporte, Observacion, Reporte, Zona


RESUMEN = """SELECT r.*,
    (SELECT count(*) FROM observaciones o WHERE o.reporte_id = r.id) AS observaciones
    FROM reportes r"""


# SOLID (S): el repositorio administra la persistencia y las transacciones de SQLite.
class RepositorioReportes:
    def __init__(self, ruta: Path, tracer: Tracer):
        self.ruta = ruta
        self.tracer = tracer

    @contextmanager
    def conexion(self) -> Iterator[sqlite3.Connection]:
        conexion = sqlite3.connect(self.ruta, timeout=5, isolation_level=None)
        try:
            conexion.row_factory = sqlite3.Row
            conexion.execute("PRAGMA foreign_keys = ON")
            conexion.execute("PRAGMA synchronous = FULL")
            yield conexion
        finally:
            conexion.close()

    @contextmanager
    def transaccion(self, *, escritura: bool) -> Iterator[sqlite3.Connection]:
        with self.conexion() as conexion:
            conexion.execute("BEGIN IMMEDIATE" if escritura else "BEGIN")
            try:
                yield conexion
                conexion.execute("COMMIT")
            except BaseException:
                if conexion.in_transaction:
                    conexion.execute("ROLLBACK")
                raise

    def iniciar(self, demo: bool) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        with self.conexion() as conexion:
            conexion.execute("PRAGMA journal_mode = WAL")
            esquema = Path(__file__).with_name("esquema.sql").read_text(encoding="utf-8")
            conexion.executescript(esquema)
        if demo:
            self.cargar_ejemplos()

    def listar(self, zona: Zona | None, estado: Estado | None) -> list[Reporte]:
        condiciones = []
        parametros = []
        if zona is not None:
            condiciones.append("r.zona = ?")
            parametros.append(zona)
        if estado is not None:
            condiciones.append("r.estado = ?")
            parametros.append(estado)
        consulta = RESUMEN + (" WHERE " + " AND ".join(condiciones) if condiciones else "")
        with self.tracer.start_as_current_span("sqlite.listar"), self.conexion() as conexion:
            return [Reporte(**dict(fila)) for fila in conexion.execute(consulta, parametros)]

    @staticmethod
    def obtener(conexion: sqlite3.Connection, reporte_id: int) -> Reporte:
        fila = conexion.execute(RESUMEN + " WHERE r.id = ?", (reporte_id,)).fetchone()
        if fila is None:
            raise ErrorReporte("REPORTE_INEXISTENTE", "El reporte indicado no existe.", 404)
        return Reporte(**dict(fila))

    @staticmethod
    def exigir_abierto(reporte: Reporte) -> None:
        if reporte.estado != "abierto":
            raise ErrorReporte("REPORTE_CERRADO", f"El reporte #{reporte.id} ya está {reporte.estado}.")

    def detalle(self, reporte_id: int) -> Detalle:
        with self.tracer.start_as_current_span("sqlite.detalle"), self.transaccion(escritura=False) as conexion:
            reporte = self.obtener(conexion, reporte_id)
            notas = conexion.execute(
                "SELECT * FROM observaciones WHERE reporte_id = ? ORDER BY id", (reporte_id,)
            )
            historial = conexion.execute(
                """SELECT * FROM eventos
                   WHERE reporte_id = ? OR reporte_id IN (SELECT id FROM reportes WHERE fusionado_en = ?)
                   ORDER BY id""",
                (reporte_id, reporte_id),
            )
            return Detalle(
                **reporte.model_dump(),
                notas=[Observacion(**dict(fila)) for fila in notas],
                historial=[Evento(**dict(fila)) for fila in historial],
            )

    @staticmethod
    def insertar(conexion: sqlite3.Connection, datos: NuevoReporte, actor: str) -> int:
        cursor = conexion.execute(
            "INSERT INTO reportes (zona, categoria, impacto, titulo, creado_por) VALUES (?, ?, ?, ?, ?)",
            (datos.zona, datos.categoria, datos.impacto, datos.titulo, actor),
        )
        reporte_id = cursor.lastrowid
        conexion.execute(
            "INSERT INTO observaciones (reporte_id, reporte_original, texto) VALUES (?, ?, ?)",
            (reporte_id, reporte_id, datos.observacion),
        )
        conexion.execute(
            "INSERT INTO eventos (reporte_id, accion, nota, actor) VALUES (?, 'creado', ?, ?)",
            (reporte_id, "Reporte registrado.", actor),
        )
        return reporte_id

    def crear(self, datos: NuevoReporte, actor: str) -> Reporte:
        with self.tracer.start_as_current_span("sqlite.crear"), self.transaccion(escritura=True) as conexion:
            return self.obtener(conexion, self.insertar(conexion, datos, actor))

    def fusionar(self, origen_id: int, datos: Fusion, actor: str, *, simular_fallo: bool) -> Reporte:
        with self.tracer.start_as_current_span("sqlite.fusionar", attributes={"reporte.id": origen_id}) as span:
            # ACID: se toma el bloqueo de escritura antes de validar ambos reportes.
            with self.transaccion(escritura=True) as conexion:
                origen = self.obtener(conexion, origen_id)
                destino = self.obtener(conexion, datos.destino_id)
                self.exigir_abierto(origen)
                self.exigir_abierto(destino)
                if origen.id == destino.id:
                    raise ErrorReporte("MISMO_REPORTE", "Selecciona dos reportes distintos.")
                if (origen.zona, origen.categoria) != (destino.zona, destino.categoria):
                    raise ErrorReporte("NO_COINCIDE", "Los reportes deben compartir zona y categoría.")

                movidas = conexion.execute(
                    "UPDATE observaciones SET reporte_id = ? WHERE reporte_id = ?", (destino.id, origen.id)
                ).rowcount
                span.add_event("observaciones_movidas", {"total": movidas})
                if simular_fallo:
                    raise FalloSimulado("Fallo de demostración antes de cerrar el reporte de origen.")

                # Los duplicados anteriores apuntan directamente al caso principal vigente.
                conexion.execute(
                    "UPDATE reportes SET fusionado_en = ? WHERE fusionado_en = ?", (destino.id, origen.id)
                )
                conexion.execute(
                    "UPDATE reportes SET estado = 'fusionado', fusionado_en = ? WHERE id = ?",
                    (destino.id, origen.id),
                )
                if origen.impacto == "bloqueo":
                    conexion.execute("UPDATE reportes SET impacto = 'bloqueo' WHERE id = ?", (destino.id,))
                conexion.execute(
                    "INSERT INTO eventos (reporte_id, accion, destino_id, nota, actor) VALUES (?, 'fusionado', ?, ?, ?)",
                    (origen.id, destino.id, datos.motivo, actor),
                )
                principal = self.obtener(conexion, destino.id)
            span.add_event("transaccion_confirmada")
            return principal

    def resolver(self, reporte_id: int, nota: str, actor: str) -> Reporte:
        with self.tracer.start_as_current_span("sqlite.resolver"), self.transaccion(escritura=True) as conexion:
            self.exigir_abierto(self.obtener(conexion, reporte_id))
            conexion.execute("UPDATE reportes SET estado = 'resuelto' WHERE id = ?", (reporte_id,))
            conexion.execute(
                "INSERT INTO eventos (reporte_id, accion, nota, actor) VALUES (?, 'resuelto', ?, ?)",
                (reporte_id, nota, actor),
            )
            return self.obtener(conexion, reporte_id)

    def cargar_ejemplos(self) -> None:
        ejemplos = (
            ("biblioteca", "ascensor", "bloqueo", "Ascensor principal fuera de servicio", "El ascensor junto a recepción no responde. La sala de estudio está en la segunda planta."),
            ("entrada", "rampa", "bloqueo", "Obstáculo en la rampa de entrada", "Hay unos maceteros sobre la rampa del acceso norte."),
            ("aulas", "senalizacion", "dificultad", "Señal del baño accesible poco visible", "La indicación del baño junto al aula A-03 está cubierta parcialmente."),
            ("biblioteca", "ascensor", "dificultad", "El ascensor no llega a la segunda planta", "Consulta realizada desde la planta baja de la biblioteca."),
        )
        with self.transaccion(escritura=True) as conexion:
            clave = conexion.execute("INSERT OR IGNORE INTO configuracion VALUES ('ejemplos_demo')")
            if clave.rowcount == 0:
                return
            for zona, categoria, impacto, titulo, observacion in ejemplos:
                datos = NuevoReporte(zona=zona, categoria=categoria, impacto=impacto, titulo=titulo, observacion=observacion)
                self.insertar(conexion, datos, "demo")
