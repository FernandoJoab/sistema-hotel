-- ReserveFD · Esquema SQLite (5 tablas del ERD de la Actividad 4)
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS usuario (
  id_usuario     INTEGER PRIMARY KEY AUTOINCREMENT,
  nombre         TEXT NOT NULL,
  correo         TEXT NOT NULL UNIQUE,
  contrasena_hash TEXT NOT NULL,
  rol            TEXT NOT NULL CHECK (rol IN ('huesped','recepcion','gerente','admin')),
  fecha_registro TEXT NOT NULL DEFAULT (date('now'))
);

CREATE TABLE IF NOT EXISTS habitacion (
  id_habitacion INTEGER PRIMARY KEY AUTOINCREMENT,
  numero        TEXT NOT NULL UNIQUE,
  tipo          TEXT NOT NULL,
  capacidad     INTEGER NOT NULL CHECK (capacidad > 0),
  estatus       TEXT NOT NULL DEFAULT 'Disponible' CHECK (estatus IN ('Disponible','Ocupada','Mantenimiento'))
);

CREATE TABLE IF NOT EXISTS tarifa (
  id_tarifa     INTEGER PRIMARY KEY AUTOINCREMENT,
  id_habitacion INTEGER NOT NULL REFERENCES habitacion(id_habitacion),
  precio_noche  REAL NOT NULL CHECK (precio_noche > 0),
  vigente_desde TEXT NOT NULL,
  vigente_hasta TEXT,
  CHECK (vigente_hasta IS NULL OR vigente_hasta >= vigente_desde)
);

CREATE TABLE IF NOT EXISTS reserva (
  id_reserva     INTEGER PRIMARY KEY AUTOINCREMENT,
  id_usuario     INTEGER NOT NULL REFERENCES usuario(id_usuario),
  id_habitacion  INTEGER NOT NULL REFERENCES habitacion(id_habitacion),
  fecha_checkin  TEXT NOT NULL,
  fecha_checkout TEXT NOT NULL,
  total          REAL NOT NULL,
  estatus        TEXT NOT NULL DEFAULT 'Confirmada' CHECK (estatus IN ('Confirmada','Modificada','Cancelada')),
  CHECK (fecha_checkout > fecha_checkin)
);

CREATE TABLE IF NOT EXISTS cobro (
  id_cobro    INTEGER PRIMARY KEY AUTOINCREMENT,
  id_reserva  INTEGER NOT NULL REFERENCES reserva(id_reserva),
  monto       REAL NOT NULL CHECK (monto > 0),
  metodo      TEXT NOT NULL,
  estatus     TEXT NOT NULL DEFAULT 'Pagado' CHECK (estatus IN ('Pagado','Rechazado')),
  fecha_cobro TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_reserva_hab_fechas ON reserva(id_habitacion, fecha_checkin, fecha_checkout);

-- Regla RNF-05: SQLite no tiene EXCLUDE, por eso el no traslape se aplica con triggers.
CREATE TRIGGER IF NOT EXISTS trg_no_traslape_insert
BEFORE INSERT ON reserva WHEN NEW.estatus <> 'Cancelada'
BEGIN
  SELECT RAISE(ABORT, 'TRASLAPE') WHERE EXISTS (
    SELECT 1 FROM reserva WHERE id_habitacion = NEW.id_habitacion AND estatus <> 'Cancelada'
      AND NEW.fecha_checkin < fecha_checkout AND NEW.fecha_checkout > fecha_checkin);
END;

CREATE TRIGGER IF NOT EXISTS trg_no_traslape_update
BEFORE UPDATE OF id_habitacion, fecha_checkin, fecha_checkout, estatus ON reserva WHEN NEW.estatus <> 'Cancelada'
BEGIN
  SELECT RAISE(ABORT, 'TRASLAPE') WHERE EXISTS (
    SELECT 1 FROM reserva WHERE id_reserva <> NEW.id_reserva AND id_habitacion = NEW.id_habitacion
      AND estatus <> 'Cancelada' AND NEW.fecha_checkin < fecha_checkout AND NEW.fecha_checkout > fecha_checkin);
END;

-- ===== Módulos agregados: configuración, bloqueos, restaurante y turnos =====
CREATE TABLE IF NOT EXISTS config (
  clave TEXT PRIMARY KEY,
  valor TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bloqueo (
  id_bloqueo    INTEGER PRIMARY KEY AUTOINCREMENT,
  id_habitacion INTEGER NOT NULL REFERENCES habitacion(id_habitacion),
  fecha_desde   TEXT NOT NULL,
  fecha_hasta   TEXT NOT NULL,           -- exclusiva, igual que el check-out
  motivo        TEXT NOT NULL,
  id_usuario    INTEGER REFERENCES usuario(id_usuario),
  CHECK (fecha_hasta > fecha_desde)
);

CREATE TABLE IF NOT EXISTS consumo (       -- ventas del restaurante
  id_consumo INTEGER PRIMARY KEY AUTOINCREMENT,
  id_reserva INTEGER REFERENCES reserva(id_reserva),
  concepto   TEXT NOT NULL,
  monto      REAL NOT NULL CHECK (monto > 0),
  metodo     TEXT NOT NULL CHECK (metodo IN ('efectivo','tarjeta','transferencia')),
  fecha_hora TEXT NOT NULL,
  id_usuario INTEGER REFERENCES usuario(id_usuario)
);

CREATE TABLE IF NOT EXISTS turno (
  id_turno INTEGER PRIMARY KEY AUTOINCREMENT,
  nombre   TEXT NOT NULL CHECK (nombre IN ('Mañana','Tarde','Noche')),
  inicio   TEXT NOT NULL,
  fin      TEXT NOT NULL,
  estado   TEXT NOT NULL DEFAULT 'Abierto' CHECK (estado IN ('Abierto','Cerrado')),
  total    REAL NOT NULL DEFAULT 0,
  reporte  TEXT                           -- JSON del corte, se guarda al cerrar el turno
);

-- Un bloqueo no puede traslaparse con reservas ni con otros bloqueos, y viceversa.
CREATE TRIGGER IF NOT EXISTS trg_bloqueo_insert
BEFORE INSERT ON bloqueo
BEGIN
  SELECT RAISE(ABORT, 'TRASLAPE') WHERE
    EXISTS (SELECT 1 FROM reserva WHERE id_habitacion = NEW.id_habitacion AND estatus <> 'Cancelada'
            AND NEW.fecha_desde < fecha_checkout AND NEW.fecha_hasta > fecha_checkin)
    OR EXISTS (SELECT 1 FROM bloqueo WHERE id_habitacion = NEW.id_habitacion
            AND NEW.fecha_desde < fecha_hasta AND NEW.fecha_hasta > fecha_desde);
END;

CREATE TRIGGER IF NOT EXISTS trg_reserva_vs_bloqueo_insert
BEFORE INSERT ON reserva WHEN NEW.estatus <> 'Cancelada'
BEGIN
  SELECT RAISE(ABORT, 'BLOQUEO') WHERE EXISTS (
    SELECT 1 FROM bloqueo WHERE id_habitacion = NEW.id_habitacion
      AND NEW.fecha_checkin < fecha_hasta AND NEW.fecha_checkout > fecha_desde);
END;

CREATE TRIGGER IF NOT EXISTS trg_reserva_vs_bloqueo_update
BEFORE UPDATE OF id_habitacion, fecha_checkin, fecha_checkout, estatus ON reserva WHEN NEW.estatus <> 'Cancelada'
BEGIN
  SELECT RAISE(ABORT, 'BLOQUEO') WHERE EXISTS (
    SELECT 1 FROM bloqueo WHERE id_habitacion = NEW.id_habitacion
      AND NEW.fecha_checkin < fecha_hasta AND NEW.fecha_checkout > fecha_desde);
END;
