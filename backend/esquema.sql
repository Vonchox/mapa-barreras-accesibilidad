BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS reportes (
    id INTEGER PRIMARY KEY,
    zona TEXT NOT NULL CHECK (zona IN ('entrada', 'biblioteca', 'aulas', 'patio', 'laboratorios', 'bienestar')),
    categoria TEXT NOT NULL CHECK (categoria IN ('ascensor', 'rampa', 'paso', 'senalizacion', 'otro')),
    impacto TEXT NOT NULL CHECK (impacto IN ('bloqueo', 'dificultad')),
    titulo TEXT NOT NULL CHECK (length(titulo) BETWEEN 5 AND 100),
    estado TEXT NOT NULL DEFAULT 'abierto' CHECK (estado IN ('abierto', 'resuelto', 'fusionado')),
    fusionado_en INTEGER REFERENCES reportes(id),
    creado_por TEXT NOT NULL,
    creado_en TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK ((estado = 'fusionado') = (fusionado_en IS NOT NULL)),
    CHECK (fusionado_en IS NULL OR fusionado_en <> id)
) STRICT;

CREATE TABLE IF NOT EXISTS observaciones (
    id INTEGER PRIMARY KEY,
    reporte_id INTEGER NOT NULL REFERENCES reportes(id),
    reporte_original INTEGER NOT NULL REFERENCES reportes(id),
    texto TEXT NOT NULL CHECK (length(texto) BETWEEN 8 AND 500),
    creada_en TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
) STRICT;

CREATE TABLE IF NOT EXISTS eventos (
    id INTEGER PRIMARY KEY,
    reporte_id INTEGER NOT NULL REFERENCES reportes(id),
    accion TEXT NOT NULL CHECK (accion IN ('creado', 'fusionado', 'resuelto')),
    destino_id INTEGER REFERENCES reportes(id),
    nota TEXT NOT NULL,
    actor TEXT NOT NULL,
    creado_en TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK ((accion = 'fusionado') = (destino_id IS NOT NULL))
) STRICT;

CREATE TABLE IF NOT EXISTS configuracion (clave TEXT PRIMARY KEY) STRICT;
CREATE INDEX IF NOT EXISTS reportes_zona_estado ON reportes(zona, estado);
CREATE INDEX IF NOT EXISTS reportes_fusionado_en ON reportes(fusionado_en);
CREATE INDEX IF NOT EXISTS observaciones_reporte ON observaciones(reporte_id);
CREATE INDEX IF NOT EXISTS eventos_reporte ON eventos(reporte_id);

COMMIT;
