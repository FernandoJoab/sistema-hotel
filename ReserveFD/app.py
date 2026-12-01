"""ReserveFD · API REST (Flask) + SQLite.  Ejecutar:  python app.py  ->  http://127.0.0.1:5000"""
import os, json, secrets, sqlite3, threading, time, datetime as dt
from functools import wraps
import bcrypt, jwt
from flask import Flask, g, jsonify, request, send_from_directory

PRODUCCION = os.environ.get("RESERVEFD_PRODUCCION") == "1"      # en la nube: sin datos de demostración
if os.environ.get("RESERVEFD_TZ") and hasattr(time, "tzset"):    # los turnos usan la hora local del hotel, no la UTC del servidor
    os.environ["TZ"] = os.environ["RESERVEFD_TZ"]
    time.tzset()

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("RESERVEFD_DB", os.path.join(BASE, "reservefd.db"))
def _secreto():
    """Clave de los tokens: variable de entorno o archivo secret.key (se crea solo y sobrevive a los reinicios)."""
    if os.environ.get("RESERVEFD_SECRET"):
        return os.environ["RESERVEFD_SECRET"]
    ruta = os.path.join(os.path.dirname(DB_PATH), "secret.key")
    if not os.path.exists(ruta):
        with open(ruta, "w") as f:
            f.write(secrets.token_hex(32))
    return open(ruta).read().strip()

SECRET = _secreto()
VERSION = "2.3"
INICIO = dt.datetime.now().replace(microsecond=0)
app = Flask(__name__, static_folder="static", static_url_path="")

# ======================= Utilidades =======================
def hoy():
    return dt.date.today()

def ahora():
    return dt.datetime.now().replace(microsecond=0)

def ts(t):
    return t.isoformat(sep=" ")

def err(msg, code):
    return jsonify(error=msg), code

def hash_pw(p):
    return bcrypt.hashpw(p.encode(), bcrypt.gensalt(12)).decode()

def noches(a, b):
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days

def fechas_validas(a, b):
    """Devuelve (entrada, salida) como texto ISO o lanza ValueError con el mensaje."""
    try:
        fa, fb = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
    except (TypeError, ValueError):
        raise ValueError("Fechas inválidas (formato AAAA-MM-DD)")
    if fb <= fa:
        raise ValueError("La salida debe ser posterior a la entrada")
    if fa < hoy():
        raise ValueError("La entrada no puede ser anterior a hoy")
    return fa.isoformat(), fb.isoformat()

def enviar_correo(dest, asunto, cuerpo):
    """NotificacionService (simulado). Para correos reales, sustituir por smtplib."""
    print(f"[CORREO] Para: {dest} | {asunto} | {cuerpo}")

def proveedor_pago(token):
    """Proveedor de pagos (simulado): un token que termina en 0000 es rechazado."""
    return not str(token).endswith("0000")

# ======================= Capa de datos =======================
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def cerrar(_):
    c = g.pop("db", None)
    if c:
        c.close()

def sembrar_produccion(con):
    """Primer arranque en la nube: solo el administrador indicado, sin cuentas ni reservas de prueba."""
    correo, pw = (os.environ.get("RESERVEFD_ADMIN_CORREO") or "").strip().lower(), os.environ.get("RESERVEFD_ADMIN_PASSWORD") or ""
    if "@" not in correo or len(pw) < 10 or pw == "12345678":
        raise RuntimeError("Producción: define RESERVEFD_ADMIN_CORREO y RESERVEFD_ADMIN_PASSWORD (mínimo 10 caracteres).")
    con.execute("INSERT INTO usuario(nombre,correo,contrasena_hash,rol) VALUES('Administrador',?,?,'admin')", (correo, hash_pw(pw)))
    for k, v in [("nombre_hotel", os.environ.get("RESERVEFD_HOTEL", "Mi Hotel")), ("restaurante", "0")]:
        con.execute("INSERT OR IGNORE INTO config(clave,valor) VALUES(?,?)", (k, v))

def init_db():
    con = sqlite3.connect(DB_PATH)
    con.executescript(open(os.path.join(BASE, "schema.sql"), encoding="utf-8").read())
    vacia = con.execute("SELECT COUNT(*) FROM usuario").fetchone()[0] == 0
    if vacia and PRODUCCION:
        sembrar_produccion(con)
    elif vacia:                                                    # base nueva o incompleta: datos de prueba
        h, hr, t0 = hash_pw("12345678"), hash_pw(secrets.token_hex(8)), ahora()
        uid = {}
        for n, c, r in [("Ana Huésped", "huesped@demo.com", "huesped"), ("Rafa Recepción", "recepcion@demo.com", "recepcion"),
                        ("Admin Sistema", "admin@demo.com", "admin"), ("Gabriela Gerente", "gerente@demo.com", "gerente")]:
            uid[r] = con.execute("INSERT INTO usuario(nombre,correo,contrasena_hash,rol) VALUES(?,?,?,?)", (n, c, h, r)).lastrowid
        invitados = [con.execute("INSERT INTO usuario(nombre,correo,contrasena_hash,rol) VALUES(?,?,?,'huesped')", (n, f"{n.split()[-1].lower()}@correo.com", hr)).lastrowid
                     for n in ["Luz Morales", "Carlos Ramírez", "Patricia Andrade", "Jorge Rodríguez", "Mónica Flores", "Sofía Alemán", "Daniel Aburto", "Elena Valdés"]]
        hab, precio = {}, {}
        for num, tipo, cap, p in [("101", "Sencilla", 1, 800), ("102", "Sencilla", 1, 800), ("103", "Sencilla", 1, 800), ("104", "Sencilla", 1, 800),
                                  ("105", "Doble", 2, 1100), ("106", "Doble", 2, 1100), ("107", "Doble", 2, 1100), ("108", "Doble", 2, 1100),
                                  ("109", "Doble", 2, 1100), ("110", "Suite", 4, 1800), ("111", "Suite", 4, 1800), ("112", "Suite", 4, 1800)]:
            hab[num] = con.execute("INSERT INTO habitacion(numero,tipo,capacidad) VALUES(?,?,?)", (num, tipo, cap)).lastrowid
            precio[num] = p
            con.execute("INSERT INTO tarifa(id_habitacion,precio_noche,vigente_desde) VALUES(?,?,?)", (hab[num], p, hoy().isoformat()))
        con.execute("UPDATE habitacion SET estatus='Mantenimiento' WHERE numero='104'")
        d = lambda n: (hoy() + dt.timedelta(days=n)).isoformat()
        for num, a, b, quien, pagada in [("101", 0, 4, invitados[1], True), ("102", 0, 2, invitados[2], False), ("102", 2, 6, invitados[3], False),
                                         ("103", 1, 3, invitados[4], 0.5), ("109", -1, 2, invitados[3], False), ("105", 3, 5, uid["huesped"], True), ("105", 8, 12, invitados[5], False),
                                         ("106", 1, 3, invitados[6], True), ("108", 0, 3, invitados[7], False), ("110", 2, 7, invitados[0], True),
                                         ("111", 5, 9, invitados[1], False), ("112", 0, 1, invitados[2], False)]:
            total = precio[num] * (b - a)
            rid = con.execute("INSERT INTO reserva(id_usuario,id_habitacion,fecha_checkin,fecha_checkout,total) VALUES(?,?,?,?,?)", (quien, hab[num], d(a), d(b), total)).lastrowid
            if pagada:                                       # True = pagada completa; 0.5 = abono de la mitad
                con.execute("INSERT INTO cobro(id_reserva,monto,metodo,fecha_cobro) VALUES(?,?,?,?)", (rid, total * (1 if pagada is True else pagada), "efectivo", ts(t0)))
        con.execute("INSERT INTO bloqueo(id_habitacion,fecha_desde,fecha_hasta,motivo,id_usuario) VALUES(?,?,?,?,?)",
                    (hab["107"], d(1), d(4), "Mantenimiento de aire acondicionado", uid["admin"]))
        con.execute("INSERT INTO consumo(concepto,monto,metodo,fecha_hora,id_usuario) VALUES('Desayuno buffet',280,'efectivo',?,?)", (ts(t0), uid["recepcion"]))
        for k, v in [("nombre_hotel", "Hotel ReserveFD"), ("restaurante", "1")]:
            con.execute("INSERT OR IGNORE INTO config(clave,valor) VALUES(?,?)", (k, v))
    con.commit()
    con.close()

def cfg(k, d=""):
    r = db().execute("SELECT valor FROM config WHERE clave=?", (k,)).fetchone()
    return r["valor"] if r else d

def precio_vigente(hid, fecha):
    r = db().execute("""SELECT precio_noche FROM tarifa WHERE id_habitacion=? AND vigente_desde<=?
                        AND (vigente_hasta IS NULL OR vigente_hasta>=?) ORDER BY vigente_desde DESC LIMIT 1""", (hid, fecha, fecha)).fetchone()
    return r["precio_noche"] if r else None

def poner_tarifa(hid, precio):
    """Tarifa manual: la anterior termina ayer y la nueva rige desde hoy."""
    c, h = db(), hoy().isoformat()
    if precio != precio_vigente(hid, h):
        c.execute("UPDATE tarifa SET vigente_hasta=? WHERE id_habitacion=? AND vigente_hasta IS NULL AND vigente_desde<?", ((hoy() - dt.timedelta(days=1)).isoformat(), hid, h))
        c.execute("DELETE FROM tarifa WHERE id_habitacion=? AND vigente_desde=?", (hid, h))
        c.execute("INSERT INTO tarifa(id_habitacion,precio_noche,vigente_desde) VALUES(?,?,?)", (hid, precio, h))

# ======================= Seguridad: JWT y roles =======================
def requiere(*roles):
    def deco(f):
        @wraps(f)
        def w(*a, **k):
            t = request.headers.get("Authorization", "").replace("Bearer ", "")
            try:
                g.u = jwt.decode(t, SECRET, algorithms=["HS256"])
            except jwt.PyJWTError:
                return err("Token inválido o ausente", 401)
            if roles and g.u["rol"] not in roles:
                return err("Rol sin permiso", 403)
            return f(*a, **k)
        return w
    return deco

# ======================= Turnos: mañana 6-14, tarde 14-22, noche 22-6 =======================
_lock, _prox = threading.Lock(), [None]

def turno_en(t):
    h = t.hour
    nombre, ih = ("Mañana", 6) if 6 <= h < 14 else ("Tarde", 14) if 14 <= h < 22 else ("Noche", 22)
    ini = t.replace(hour=ih, minute=0, second=0)
    if ih == 22 and h < 6:                  # madrugada: la noche empezó ayer a las 22:00
        ini -= dt.timedelta(days=1)
    return nombre, ini, ini + dt.timedelta(hours=8)

def armar_reporte(con, ini, fin):
    """Todos los ingresos de dinero entre ini y fin (hospedaje + restaurante)."""
    cob = [dict(r) for r in con.execute("""SELECT c.id_cobro, c.id_reserva, c.monto, c.metodo, c.fecha_cobro AS fecha, u.nombre AS huesped, h.numero
        FROM cobro c JOIN reserva r ON r.id_reserva=c.id_reserva JOIN usuario u ON u.id_usuario=r.id_usuario JOIN habitacion h ON h.id_habitacion=r.id_habitacion
        WHERE c.estatus='Pagado' AND c.fecha_cobro>=? AND c.fecha_cobro<? ORDER BY c.fecha_cobro""", (ini, fin))]
    con_ = [dict(r) for r in con.execute("""SELECT id_consumo, concepto, monto, metodo, fecha_hora AS fecha, id_reserva FROM consumo
        WHERE fecha_hora>=? AND fecha_hora<? ORDER BY fecha_hora""", (ini, fin))]
    por = {}
    for x in cob + con_:
        por[x["metodo"]] = por.get(x["metodo"], 0) + x["monto"]
    th, tr = sum(x["monto"] for x in cob), sum(x["monto"] for x in con_)
    return dict(cobros=cob, consumos=con_, total_hospedaje=th, total_restaurante=tr, total=th + tr, por_metodo=por)

def revisar_turno():
    """Cierra el turno vencido (guardando su reporte) y abre el turno actual. Seguro entre procesos e hilos."""
    with _lock:
        con = sqlite3.connect(DB_PATH, timeout=15, isolation_level=None)
        con.row_factory = sqlite3.Row
        try:
            con.execute("BEGIN IMMEDIATE")
            t = ahora()
            ab = con.execute("SELECT * FROM turno WHERE estado='Abierto' ORDER BY id_turno DESC LIMIT 1").fetchone()
            if ab and ts(t) >= ab["fin"]:
                rep = armar_reporte(con, ab["inicio"], ab["fin"])
                con.execute("UPDATE turno SET estado='Cerrado', total=?, reporte=? WHERE id_turno=?", (rep["total"], json.dumps(rep, ensure_ascii=False), ab["id_turno"]))
                ab = None
            if not ab:
                n, i, f = turno_en(t)
                con.execute("INSERT INTO turno(nombre,inicio,fin) VALUES(?,?,?)", (n, ts(i), ts(f)))
                ab = con.execute("SELECT * FROM turno WHERE estado='Abierto' ORDER BY id_turno DESC LIMIT 1").fetchone()
            con.execute("COMMIT")
            _prox[0] = dt.datetime.fromisoformat(ab["fin"])
        except Exception:
            try:
                con.execute("ROLLBACK")
            except Exception:
                pass
            raise
        finally:
            con.close()

@app.before_request
def vigilar_turno():
    if request.path.startswith("/api/") and (_prox[0] is None or ahora() >= _prox[0]):
        revisar_turno()

def _hilo():                       # el cambio de turno ocurre solo, aunque nadie use el sistema
    while True:
        time.sleep(20)
        try:
            if _prox[0] is None or ahora() >= _prox[0]:
                revisar_turno()
        except Exception as e:
            print("[TURNO] error:", e)

def _turno_dict(r):
    return {k: r[k] for k in ("id_turno", "nombre", "inicio", "fin", "estado", "total")}

@app.get("/api/turnos/actual")
@requiere("recepcion", "admin", "gerente")
def turno_actual():
    ab = db().execute("SELECT * FROM turno WHERE estado='Abierto' ORDER BY id_turno DESC LIMIT 1").fetchone()
    ult = db().execute("SELECT * FROM turno WHERE estado='Cerrado' ORDER BY id_turno DESC LIMIT 1").fetchone()
    return jsonify(turno=_turno_dict(ab), parcial=armar_reporte(db(), ab["inicio"], ab["fin"]), ultimo_cerrado=_turno_dict(ult) if ult else None)

@app.get("/api/turnos")
@requiere("recepcion", "admin", "gerente")
def turnos():
    f = db().execute("SELECT * FROM turno WHERE estado='Cerrado' ORDER BY id_turno DESC LIMIT 40").fetchall()
    return jsonify([_turno_dict(r) for r in f])

@app.get("/api/turnos/<int:tid>")
@requiere("recepcion", "admin", "gerente")
def turno_detalle(tid):
    r = db().execute("SELECT * FROM turno WHERE id_turno=?", (tid,)).fetchone()
    if not r:
        return err("Turno no encontrado", 404)
    rep = json.loads(r["reporte"]) if r["reporte"] else armar_reporte(db(), r["inicio"], r["fin"])
    return jsonify(turno=_turno_dict(r), reporte=rep)

# ======================= Autenticación (RF-01, RF-02) =======================
@app.post("/api/auth/registro")                                   # E1
def registro():
    d = request.get_json(silent=True) or {}
    nombre, correo, pw = (d.get("nombre") or "").strip(), (d.get("correo") or "").strip().lower(), d.get("contrasena") or ""
    if not nombre or "@" not in correo:
        return err("Captura nombre y un correo válido", 422)
    if len(pw) < 8:
        return err("La contraseña debe tener al menos 8 caracteres", 422)
    try:
        c = db().execute("INSERT INTO usuario(nombre,correo,contrasena_hash,rol) VALUES(?,?,?,'huesped')", (nombre, correo, hash_pw(pw)))
        db().commit()
    except sqlite3.IntegrityError:
        return err("Este correo ya está registrado", 409)
    enviar_correo(correo, "Bienvenido a ReserveFD", f"Hola {nombre}, tu cuenta fue creada.")
    return jsonify(id_usuario=c.lastrowid, mensaje="Cuenta creada"), 201

_fallos = {}

def _bloqueado(clave):
    """Máximo 5 intentos fallidos cada 10 minutos por equipo y correo (frena adivinar contraseñas)."""
    _fallos[clave] = [t for t in _fallos.get(clave, []) if time.time() - t < 600]
    return len(_fallos[clave]) >= 5

@app.post("/api/auth/login")                                      # E2
def login():
    d = request.get_json(silent=True) or {}
    correo = (d.get("correo") or "").strip().lower()
    clave = (request.remote_addr, correo)
    if _bloqueado(clave):
        return err("Demasiados intentos fallidos. Espera 10 minutos e inténtalo de nuevo", 429)
    u = db().execute("SELECT * FROM usuario WHERE correo=?", (correo,)).fetchone()
    if not u or not bcrypt.checkpw((d.get("contrasena") or "").encode(), u["contrasena_hash"].encode()):
        _fallos.setdefault(clave, []).append(time.time())
        return err("Correo o contraseña incorrectos", 401)
    _fallos.pop(clave, None)
    tok = jwt.encode({"uid": u["id_usuario"], "rol": u["rol"], "exp": dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=12)}, SECRET, algorithm="HS256")
    if isinstance(tok, bytes):
        tok = tok.decode()
    return jsonify(token=tok, rol=u["rol"], nombre=u["nombre"], expira_en=43200)

@app.post("/api/auth/recuperar")                                  # E3
def recuperar():
    correo = ((request.get_json(silent=True) or {}).get("correo") or "").strip().lower()
    if db().execute("SELECT 1 FROM usuario WHERE correo=?", (correo,)).fetchone():
        enviar_correo(correo, "Recuperar contraseña", "Enlace para restablecer tu contraseña (simulado).")
    return jsonify(mensaje="Si el correo existe, se enviaron instrucciones"), 202

# ======================= Configuración del hotel =======================
@app.get("/api/config")
def leer_config():
    return jsonify(nombre_hotel=cfg("nombre_hotel", "Hotel ReserveFD"), restaurante=cfg("restaurante", "0") == "1", version=VERSION, demo=not PRODUCCION)

@app.put("/api/config")
@requiere("admin")
def guardar_config():
    d = request.get_json(silent=True) or {}
    nombre = (d.get("nombre_hotel") or "").strip()
    if not nombre:
        return err("Captura el nombre del hotel", 422)
    for k, v in (("nombre_hotel", nombre), ("restaurante", "1" if d.get("restaurante") else "0")):
        db().execute("INSERT OR REPLACE INTO config(clave,valor) VALUES(?,?)", (k, v))
    db().commit()
    return leer_config()

# ======================= Habitaciones, tarifas y calendario =======================
@app.get("/api/habitaciones/disponibles")                         # E4
@requiere("huesped", "recepcion", "admin")
def disponibles():
    try:
        a, b = fechas_validas(request.args.get("entrada"), request.args.get("salida"))
    except ValueError as e:
        return err(str(e), 422)
    tipo = request.args.get("tipo", "")
    filas = db().execute("""SELECT h.* FROM habitacion h WHERE h.estatus<>'Mantenimiento' AND (?='' OR h.tipo=?)
        AND NOT EXISTS (SELECT 1 FROM reserva r WHERE r.id_habitacion=h.id_habitacion AND r.estatus<>'Cancelada' AND ?<r.fecha_checkout AND ?>r.fecha_checkin)
        AND NOT EXISTS (SELECT 1 FROM bloqueo k WHERE k.id_habitacion=h.id_habitacion AND ?<k.fecha_hasta AND ?>k.fecha_desde)
        ORDER BY h.numero""", (tipo, tipo, a, b, a, b)).fetchall()
    out = []
    for h in filas:
        p = precio_vigente(h["id_habitacion"], a)
        if p:
            out.append(dict(id_habitacion=h["id_habitacion"], numero=h["numero"], tipo=h["tipo"], precio_noche=p, noches=noches(a, b), total=p * noches(a, b)))
    return jsonify(out)

@app.get("/api/habitaciones")
@requiere("admin", "recepcion", "gerente")
def listar_habitaciones():
    f = db().execute("SELECT * FROM habitacion ORDER BY numero").fetchall()
    return jsonify([dict(h, precio_noche=precio_vigente(h["id_habitacion"], hoy().isoformat())) for h in f])

@app.post("/api/habitaciones")                                    # alta de habitaciones
@requiere("admin")
def agregar_habitacion():
    d = request.get_json(silent=True) or {}
    num, tipo = str(d.get("numero") or "").strip(), (d.get("tipo") or "").strip()
    try:
        cap, precio = int(d.get("capacidad")), float(d.get("precio_noche"))
    except (TypeError, ValueError):
        return err("Capacidad o precio inválidos", 422)
    if not num or not tipo or cap < 1 or precio <= 0:
        return err("Captura número, tipo, capacidad (mínimo 1) y un precio mayor a 0", 422)
    try:
        hid = db().execute("INSERT INTO habitacion(numero,tipo,capacidad) VALUES(?,?,?)", (num, tipo, cap)).lastrowid
    except sqlite3.IntegrityError:
        return err("Ya existe una habitación con ese número", 409)
    db().execute("INSERT INTO tarifa(id_habitacion,precio_noche,vigente_desde) VALUES(?,?,?)", (hid, precio, hoy().isoformat()))
    db().commit()
    return jsonify(id_habitacion=hid, numero=num, tipo=tipo, precio_noche=precio), 201

@app.put("/api/habitaciones/<int:hid>")                           # E10
@requiere("admin")
def editar_habitacion(hid):
    d = request.get_json(silent=True) or {}
    if not db().execute("SELECT 1 FROM habitacion WHERE id_habitacion=?", (hid,)).fetchone():
        return err("Habitación no encontrada", 404)
    if d.get("estatus") not in ("Disponible", "Ocupada", "Mantenimiento"):
        return err("Estatus inválido", 422)
    try:
        precio = float(d.get("precio_noche"))
    except (TypeError, ValueError):
        return err("Precio inválido", 422)
    if precio <= 0:
        return err("El precio por noche debe ser mayor a 0", 422)
    db().execute("UPDATE habitacion SET estatus=? WHERE id_habitacion=?", (d["estatus"], hid))
    poner_tarifa(hid, precio)
    db().commit()
    return jsonify(id_habitacion=hid, estatus=d["estatus"], precio_noche=precio)

@app.put("/api/tarifas/tipo")                                     # tarifa manual para todo un tipo de habitación
@requiere("admin")
def tarifa_por_tipo():
    d = request.get_json(silent=True) or {}
    try:
        precio = float(d.get("precio_noche"))
    except (TypeError, ValueError):
        return err("Precio inválido", 422)
    ids = [r["id_habitacion"] for r in db().execute("SELECT id_habitacion FROM habitacion WHERE tipo=?", (d.get("tipo"),))]
    if precio <= 0 or not ids:
        return err("Elige un tipo existente y un precio mayor a 0", 422)
    for hid in ids:
        poner_tarifa(hid, precio)
    db().commit()
    return jsonify(tipo=d["tipo"], habitaciones=len(ids), precio_noche=precio)

SQL_RES = """SELECT r.*, h.numero, h.tipo, u.nombre AS huesped, u.correo AS correo,
  COALESCE((SELECT SUM(c.monto) FROM cobro c WHERE c.id_reserva=r.id_reserva AND c.estatus='Pagado'), 0) AS pagado
  FROM reserva r JOIN habitacion h USING(id_habitacion) JOIN usuario u USING(id_usuario)"""

def fila(r):
    """Reserva con su saldo: lo que falta por cobrar (el total puede cambiar si se modifica la reserva)."""
    d = dict(r)
    d["saldo"] = round(max(d["total"] - d["pagado"], 0), 2)
    d["pagada"] = d["saldo"] <= 0.005
    return d

@app.get("/api/calendario")                                       # tablero de habitaciones × días
@requiere("recepcion", "admin", "gerente")
def calendario():
    try:
        desde = dt.date.fromisoformat(request.args.get("desde") or hoy().isoformat())
        n = max(1, min(int(request.args.get("dias", 14)), 31))
    except ValueError:
        return err("Parámetros inválidos", 422)
    hasta = desde + dt.timedelta(days=n)
    tipo, q = request.args.get("tipo", ""), request.args.get("q", "").strip()
    todas = db().execute("SELECT * FROM habitacion ORDER BY numero").fetchall()
    habs = [dict(h) for h in todas if (not tipo or h["tipo"] == tipo) and (not q or q in h["numero"])]
    ids = {h["id_habitacion"] for h in habs}
    res = [fila(r) for r in db().execute(
        SQL_RES + " WHERE r.estatus<>'Cancelada' AND r.fecha_checkin<? AND r.fecha_checkout>? ORDER BY r.fecha_checkin", (hasta.isoformat(), desde.isoformat()))]
    blo = [dict(b) for b in db().execute("""SELECT b.*, h.numero FROM bloqueo b JOIN habitacion h USING(id_habitacion)
        WHERE b.fecha_desde<? AND b.fecha_hasta>?""", (hasta.isoformat(), desde.isoformat()))]
    total = sum(1 for h in todas if h["estatus"] != "Mantenimiento") or 1
    dias = []
    for i in range(n):
        f = (desde + dt.timedelta(days=i)).isoformat()
        oc = sum(1 for r in res if r["fecha_checkin"] <= f < r["fecha_checkout"])
        dias.append(dict(fecha=f, pct=min(round(100 * oc / total), 100)))
    return jsonify(desde=desde.isoformat(), dias=dias, tipos=sorted({h["tipo"] for h in todas}), habitaciones=habs,
                   reservas=[r for r in res if r["id_habitacion"] in ids], bloqueos=[b for b in blo if b["id_habitacion"] in ids])

# ======================= Bloqueo de habitaciones =======================
@app.get("/api/bloqueos")
@requiere("recepcion", "admin", "gerente")
def listar_bloqueos():
    f = db().execute("""SELECT b.*, h.numero FROM bloqueo b JOIN habitacion h USING(id_habitacion)
        WHERE b.fecha_hasta>=? ORDER BY b.fecha_desde""", (hoy().isoformat(),)).fetchall()
    return jsonify([dict(b) for b in f])

@app.post("/api/bloqueos")
@requiere("recepcion", "admin")
def crear_bloqueo():
    d = request.get_json(silent=True) or {}
    try:
        a, b = fechas_validas(d.get("fecha_desde"), d.get("fecha_hasta"))
    except ValueError as e:
        return err(str(e), 422)
    motivo = (d.get("motivo") or "").strip()
    if not motivo or not db().execute("SELECT 1 FROM habitacion WHERE id_habitacion=?", (d.get("id_habitacion"),)).fetchone():
        return err("Elige una habitación y captura el motivo", 422)
    try:
        c = db().execute("INSERT INTO bloqueo(id_habitacion,fecha_desde,fecha_hasta,motivo,id_usuario) VALUES(?,?,?,?,?)", (d["id_habitacion"], a, b, motivo, g.u["uid"]))
        db().commit()
    except sqlite3.IntegrityError:
        return err("La habitación tiene reservas o bloqueos en esas fechas", 409)
    return jsonify(id_bloqueo=c.lastrowid), 201

@app.delete("/api/bloqueos/<int:bid>")
@requiere("recepcion", "admin")
def liberar_bloqueo(bid):
    if db().execute("DELETE FROM bloqueo WHERE id_bloqueo=?", (bid,)).rowcount == 0:
        return err("Bloqueo no encontrado", 404)
    db().commit()
    return jsonify(id_bloqueo=bid, liberado=True)

# ======================= Reservas (RF-03, RF-06) =======================
def cargar(rid):
    """Devuelve (reserva, error). El huésped solo accede a sus reservas."""
    r = db().execute(SQL_RES + " WHERE r.id_reserva=?", (rid,)).fetchone()
    if not r or (g.u["rol"] == "huesped" and r["id_usuario"] != g.u["uid"]):
        return None, err("Reserva no encontrada", 404)
    return r, None

def motivo_conflicto(ex):
    return "La habitación está bloqueada en esas fechas" if "BLOQUEO" in str(ex) else "La habitación ya está ocupada en esas fechas"

@app.get("/api/reservas")                                         # E12
@requiere("huesped", "recepcion", "admin", "gerente")
def listar_reservas():
    q, p = SQL_RES, ()
    if g.u["rol"] == "huesped":
        q, p = q + " WHERE r.id_usuario=?", (g.u["uid"],)
    f = db().execute(q + " ORDER BY r.id_reserva DESC", p).fetchall()
    return jsonify([fila(x) for x in f])

@app.post("/api/reservas")                                        # E5
@requiere("huesped", "recepcion", "admin")
def crear_reserva():
    d = request.get_json(silent=True) or {}
    try:
        a, b = fechas_validas(d.get("fecha_checkin"), d.get("fecha_checkout"))
    except ValueError as e:
        return err(str(e), 422)
    hab = db().execute("SELECT * FROM habitacion WHERE id_habitacion=?", (d.get("id_habitacion"),)).fetchone()
    if not hab or hab["estatus"] == "Mantenimiento":
        return err("La habitación no está disponible", 409)
    p = precio_vigente(hab["id_habitacion"], a)
    if g.u["rol"] == "huesped":
        uid = g.u["uid"]
    else:                                                          # recepción: elige o crea al huésped y puede fijar la tarifa a mano
        nombre, correo = (d.get("huesped_nombre") or "").strip(), (d.get("huesped_correo") or "").strip().lower()
        if not nombre or "@" not in correo:
            return err("Captura el nombre y el correo del huésped", 422)
        if d.get("precio_noche") not in (None, ""):
            try:
                p = float(d["precio_noche"])
            except (TypeError, ValueError):
                return err("Tarifa inválida", 422)
        u = db().execute("SELECT id_usuario FROM usuario WHERE correo=?", (correo,)).fetchone()
        uid = u["id_usuario"] if u else db().execute("INSERT INTO usuario(nombre,correo,contrasena_hash,rol) VALUES(?,?,?,'huesped')", (nombre, correo, hash_pw(secrets.token_hex(8)))).lastrowid
    if not p or p <= 0:
        return err("La habitación no tiene una tarifa válida", 422)
    try:
        c = db().execute("INSERT INTO reserva(id_usuario,id_habitacion,fecha_checkin,fecha_checkout,total) VALUES(?,?,?,?,?)", (uid, hab["id_habitacion"], a, b, p * noches(a, b)))
        db().commit()
    except sqlite3.IntegrityError as ex:
        db().rollback()
        return err(motivo_conflicto(ex), 409)                      # trigger anti-traslape / bloqueo
    return jsonify(id_reserva=c.lastrowid, estatus="Confirmada", total=p * noches(a, b), precio_noche=p), 201

@app.put("/api/reservas/<int:rid>")                               # E6
@requiere("huesped", "recepcion", "admin")
def modificar_reserva(rid):
    r, e = cargar(rid)
    if e:
        return e
    if r["estatus"] == "Cancelada":
        return err("La reserva está cancelada", 409)
    if r["fecha_checkin"] <= hoy().isoformat():
        return err("El check-in ya ocurrió: solo se modifica antes", 403)
    d = request.get_json(silent=True) or {}
    try:
        a, b = fechas_validas(d.get("fecha_checkin"), d.get("fecha_checkout"))
    except ValueError as ex:
        return err(str(ex), 422)
    total = precio_vigente(r["id_habitacion"], a) * noches(a, b)
    try:
        db().execute("UPDATE reserva SET fecha_checkin=?,fecha_checkout=?,total=?,estatus='Modificada' WHERE id_reserva=?", (a, b, total, rid))
        db().commit()
    except sqlite3.IntegrityError as ex:
        db().rollback()
        return err(motivo_conflicto(ex), 409)
    return jsonify(id_reserva=rid, estatus="Modificada", total=total)

@app.delete("/api/reservas/<int:rid>")                            # E7 (cancelación)
@requiere("huesped", "recepcion", "admin")
def cancelar_reserva(rid):
    r, e = cargar(rid)
    if e:
        return e
    if r["fecha_checkin"] <= hoy().isoformat():
        return err("El check-in ya ocurrió: solo se cancela antes", 403)
    db().execute("UPDATE reserva SET estatus='Cancelada' WHERE id_reserva=?", (rid,))
    db().commit()
    return jsonify(id_reserva=rid, estatus="Cancelada")

# ======================= Cobro y comprobante (RF-04, RF-05) =======================
@app.post("/api/reservas/<int:rid>/cobro")                        # E8
@requiere("huesped", "recepcion", "admin")
def cobrar(rid):
    r, e = cargar(rid)
    if e:
        return e
    if r["estatus"] == "Cancelada":
        return err("La reserva está cancelada", 409)
    saldo = round(r["total"] - r["pagado"], 2)
    if saldo <= 0.005:
        return err("La reserva ya está pagada", 409)
    d = request.get_json(silent=True) or {}
    monto = saldo                                                  # el huésped paga el saldo completo; recepción puede registrar abonos
    if g.u["rol"] != "huesped" and d.get("monto") not in (None, ""):
        try:
            monto = round(float(d["monto"]), 2)
        except (TypeError, ValueError):
            return err("Monto inválido", 422)
        if monto <= 0 or monto > saldo + 0.005:
            return err(f"El monto debe ser mayor a 0 y no pasar del saldo (${saldo:.2f})", 422)
    metodo = "tarjeta" if g.u["rol"] == "huesped" else d.get("metodo", "efectivo")
    if metodo not in ("tarjeta", "efectivo", "transferencia"):
        return err("Método de pago inválido", 422)
    if metodo == "tarjeta" and (g.u["rol"] == "huesped" or d.get("token_pago")) and not proveedor_pago(d.get("token_pago", "")):
        return err("Pago rechazado. Puedes reintentar", 402)       # no se registra el cobro
    c = db().execute("INSERT INTO cobro(id_reserva,monto,metodo,fecha_cobro) VALUES(?,?,?,?)", (rid, monto, metodo, ts(ahora())))
    db().commit()
    correo = db().execute("SELECT correo FROM usuario WHERE id_usuario=?", (r["id_usuario"],)).fetchone()["correo"]
    enviar_correo(correo, f"Confirmación de la reserva #{rid}", f"Habitación {r['numero']}, {r['fecha_checkin']} a {r['fecha_checkout']}. Monto: ${monto:.2f}")
    return jsonify(id_cobro=c.lastrowid, monto=monto, saldo_restante=round(saldo - monto, 2), estatus="Pagado", comprobante_enviado=True), 201

@app.get("/api/reservas/<int:rid>/comprobante")                   # E9
@requiere("huesped", "recepcion", "admin")
def comprobante(rid):
    r, e = cargar(rid)
    if e:
        return e
    c = db().execute("SELECT * FROM cobro WHERE id_reserva=? AND estatus='Pagado' ORDER BY id_cobro DESC LIMIT 1", (rid,)).fetchone()
    if not c:
        return err("No existe cobro para la reserva", 404)
    return jsonify(folio=c["id_cobro"], reserva=rid, habitacion=r["numero"], tipo=r["tipo"], entrada=r["fecha_checkin"],
                   salida=r["fecha_checkout"], monto=c["monto"], estatus=c["estatus"], fecha=c["fecha_cobro"], metodo=c["metodo"], huesped=r["huesped"],
                   total_reserva=r["total"], saldo=fila(r)["saldo"])

# ======================= Restaurante =======================
@app.post("/api/restaurante/consumos")
@requiere("recepcion", "admin")
def registrar_consumo():
    if cfg("restaurante", "0") != "1":
        return err("El hotel no tiene restaurante habilitado (Configuración)", 409)
    d = request.get_json(silent=True) or {}
    concepto, metodo = (d.get("concepto") or "").strip(), d.get("metodo")
    try:
        monto = float(d.get("monto"))
    except (TypeError, ValueError):
        return err("Monto inválido", 422)
    if not concepto or monto <= 0 or metodo not in ("efectivo", "tarjeta", "transferencia"):
        return err("Captura concepto, monto mayor a 0 y método de pago", 422)
    c = db().execute("INSERT INTO consumo(concepto,monto,metodo,fecha_hora,id_usuario) VALUES(?,?,?,?,?)", (concepto, monto, metodo, ts(ahora()), g.u["uid"]))
    db().commit()
    return jsonify(id_consumo=c.lastrowid, monto=monto), 201

@app.get("/api/restaurante/consumos")
@requiere("recepcion", "admin", "gerente")
def listar_consumos():
    f = db().execute("SELECT * FROM consumo WHERE date(fecha_hora)=? ORDER BY fecha_hora DESC", (hoy().isoformat(),)).fetchall()
    return jsonify([dict(x) for x in f])

# ======================= Reporte de ocupación (RF-08) =======================
@app.get("/api/reportes/ocupacion")                               # E11
@requiere("gerente", "admin")
def reporte():
    try:
        a, b = dt.date.fromisoformat(request.args.get("desde")), dt.date.fromisoformat(request.args.get("hasta"))
        if b < a or (b - a).days > 30:
            raise ValueError
    except (TypeError, ValueError):
        return err("Rango de fechas inválido (máximo 31 días)", 422)
    total = db().execute("SELECT COUNT(*) n FROM habitacion WHERE estatus<>'Mantenimiento'").fetchone()["n"]
    out, d = [], a
    while d <= b:
        oc = db().execute("SELECT COUNT(*) n FROM reserva WHERE estatus<>'Cancelada' AND fecha_checkin<=? AND ?<fecha_checkout", (d.isoformat(), d.isoformat())).fetchone()["n"]
        out.append(dict(fecha=d.isoformat(), ocupadas=oc, disponibles=max(total - oc, 0)))
        d += dt.timedelta(days=1)
    return jsonify(out)

# ======================= Pagos pendientes y adeudos =======================
@app.get("/api/pagos/pendientes")
@requiere("recepcion", "admin", "gerente")
def pagos_pendientes():
    h, out = hoy().isoformat(), []
    for r in map(fila, db().execute(SQL_RES + " WHERE r.estatus<>'Cancelada' ORDER BY r.fecha_checkin, r.id_reserva")):
        if r["saldo"] > 0.005:
            r["estado_pago"] = "Vencido" if r["fecha_checkin"] < h else ("Hoy" if r["fecha_checkin"] == h else "Próximo")
            r["dias_atraso"] = max((hoy() - dt.date.fromisoformat(r["fecha_checkin"])).days, 0)
            out.append(r)
    resumen = lambda e: dict(n=sum(1 for x in out if x["estado_pago"] == e), total=round(sum(x["saldo"] for x in out if x["estado_pago"] == e), 2))
    return jsonify(pendientes=out, total_pendiente=round(sum(x["saldo"] for x in out), 2), vencidos=resumen("Vencido"), hoy=resumen("Hoy"), proximos=resumen("Próximo"))

# ======================= Reportes por fecha =======================
def rango_fechas():
    try:
        a = dt.date.fromisoformat(request.args.get("desde") or hoy().isoformat())
        b = dt.date.fromisoformat(request.args.get("hasta") or a.isoformat())
        if b < a or (b - a).days > 30:
            raise ValueError
    except ValueError:
        return None, None
    return a, b

@app.get("/api/reportes/ocupacion/dia")                           # detalle de ocupación de una fecha
@requiere("gerente", "admin")
def ocupacion_dia():
    try:
        f = dt.date.fromisoformat(request.args.get("fecha") or hoy().isoformat()).isoformat()
    except ValueError:
        return err("Fecha inválida", 422)
    habs = db().execute("SELECT * FROM habitacion ORDER BY numero").fetchall()
    en_casa = [fila(r) for r in db().execute(SQL_RES + " WHERE r.estatus<>'Cancelada' AND r.fecha_checkin<=? AND ?<r.fecha_checkout ORDER BY h.numero", (f, f))]
    llegadas = [r for r in en_casa if r["fecha_checkin"] == f]
    salidas = [fila(r) for r in db().execute(SQL_RES + " WHERE r.estatus<>'Cancelada' AND r.fecha_checkout=? ORDER BY h.numero", (f,))]
    bloqueos = [dict(b) for b in db().execute("SELECT b.*, h.numero FROM bloqueo b JOIN habitacion h USING(id_habitacion) WHERE b.fecha_desde<=? AND ?<b.fecha_hasta ORDER BY h.numero", (f, f))]
    mant = sum(1 for x in habs if x["estatus"] == "Mantenimiento")
    ocup, bloq = len(en_casa), len({b["id_habitacion"] for b in bloqueos})
    vendibles = max(len(habs) - mant, 1)
    return jsonify(fecha=f, total_habitaciones=len(habs), ocupadas=ocup, bloqueadas=bloq, mantenimiento=mant,
                   libres=max(len(habs) - mant - ocup - bloq, 0), pct=round(100 * ocup / vendibles, 1),
                   en_casa=en_casa, llegadas=llegadas, salidas=salidas, bloqueos=bloqueos)

@app.get("/api/reportes/ventas")                                  # ventas (hospedaje + restaurante) de un día o rango
@requiere("gerente", "admin")
def reporte_ventas():
    a, b = rango_fechas()
    if not a:
        return err("Rango de fechas inválido (máximo 31 días)", 422)
    rep = armar_reporte(db(), a.isoformat() + " 00:00:00", (b + dt.timedelta(days=1)).isoformat() + " 00:00:00")
    por_turno, por_dia = {"Mañana": 0, "Tarde": 0, "Noche": 0}, {}
    for i in range((b - a).days + 1):
        por_dia[(a + dt.timedelta(days=i)).isoformat()] = dict(hospedaje=0, restaurante=0)
    for clave, lista in (("hospedaje", rep["cobros"]), ("restaurante", rep["consumos"])):
        for x in lista:
            por_turno[turno_en(dt.datetime.fromisoformat(x["fecha"]))[0]] += x["monto"]
            por_dia[x["fecha"][:10]][clave] += x["monto"]
    return jsonify(desde=a.isoformat(), hasta=b.isoformat(), **rep, por_turno=por_turno,
                   por_dia=[dict(fecha=k, total=v["hospedaje"] + v["restaurante"], **v) for k, v in por_dia.items()])

@app.errorhandler(Exception)
def fallo(e):
    """Cualquier error se devuelve como JSON con el motivo, para que la interfaz lo muestre."""
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        return err(e.description, e.code)
    app.logger.exception(e)
    return err(f"Error interno del servidor: {e}", 500)

@app.get("/api/sistema")                                          # para saber exactamente qué copia está corriendo
@requiere("admin")
def sistema():
    return jsonify(version=VERSION, carpeta=BASE, base_de_datos=DB_PATH, servidor_iniciado=INICIO.isoformat(sep=" "))

@app.after_request
def sin_cache(r):
    """La interfaz nunca se guarda en la caché del navegador: siempre se ve la versión que está en el servidor."""
    if not request.path.startswith("/api/"):
        r.headers["Cache-Control"] = "no-store"
    r.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin"})
    return r

@app.get("/")
def inicio():
    return send_from_directory(app.static_folder, "index.html")

init_db()        # se ejecuta siempre (python app.py, flask run...) y es seguro repetirlo
revisar_turno()
threading.Thread(target=_hilo, daemon=True).start()

if __name__ == "__main__":
    app.run(debug=True)
