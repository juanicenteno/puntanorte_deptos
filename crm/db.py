"""
Base de datos del CRM Punta Norte Deptos (SQLite, sin dependencias externas).
El archivo vive en crm/data/crm.db (ignorado por git).
"""

import datetime as dt
import hashlib
import os
import secrets
import sqlite3

CARPETA_DATOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
RUTA_DB = os.path.join(CARPETA_DATOS, "crm.db")
CARPETA_ADJUNTOS = os.path.join(CARPETA_DATOS, "adjuntos")

# Qué se puede adjuntar a una reserva y cuánto puede pesar
ADJUNTOS_TIPOS = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
ADJUNTOS_MAX_MB = 10

# Estados de una fila de ocupación:
#   tipo = reserva        -> estado sin_sena (pendiente de pago) | con_sena | cancelada
#   tipo = bloqueo        -> bloqueada por otro motivo
#   tipo = interna        -> ocupación interna (uso de la empresa o de los dueños)
#   tipo = mantenimiento  -> unidad fuera de servicio
# "Disponible" no es una fila: es la ausencia de ocupación en ese rango.
TIPOS = ("reserva", "bloqueo", "interna", "mantenimiento")
ESTADOS = ("sin_sena", "con_sena", "cancelada")

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY,
    usuario TEXT NOT NULL UNIQUE,
    nombre TEXT NOT NULL,
    clave_hash TEXT NOT NULL,
    rol TEXT NOT NULL DEFAULT 'operador' CHECK (rol IN ('admin', 'operador')),
    activo INTEGER NOT NULL DEFAULT 1,
    creado TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sesiones (
    token TEXT PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
    creado TEXT NOT NULL,
    vence TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS complejos (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL,
    ubicacion TEXT NOT NULL,
    publicado INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS departamentos (
    id INTEGER PRIMARY KEY,
    complejo_id INTEGER NOT NULL REFERENCES complejos(id),
    nombre TEXT NOT NULL,
    tipologia TEXT NOT NULL DEFAULT '',
    camas TEXT NOT NULL DEFAULT '',
    capacidad INTEGER NOT NULL DEFAULT 4,
    tarifa_neta REAL NOT NULL DEFAULT 0,
    vendible INTEGER NOT NULL DEFAULT 1,
    activo INTEGER NOT NULL DEFAULT 1,
    notas TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS empresas (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL,
    cuit TEXT NOT NULL DEFAULT '',
    contacto TEXT NOT NULL DEFAULT '',
    telefono TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    cond_iva TEXT NOT NULL DEFAULT '',
    limite_credito REAL NOT NULL DEFAULT 0,
    notas TEXT NOT NULL DEFAULT '',
    creado TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reservas (
    id INTEGER PRIMARY KEY,
    grupo_id TEXT,
    tipo TEXT NOT NULL DEFAULT 'reserva'
        CHECK (tipo IN ('reserva', 'bloqueo', 'interna', 'mantenimiento')),
    depto_id INTEGER NOT NULL REFERENCES departamentos(id),
    empresa_id INTEGER REFERENCES empresas(id),
    huesped TEXT NOT NULL DEFAULT '',
    adultos INTEGER NOT NULL DEFAULT 1,
    menores INTEGER NOT NULL DEFAULT 0,
    edades_menores TEXT NOT NULL DEFAULT '',
    motivo TEXT NOT NULL DEFAULT '',
    mascotas TEXT NOT NULL DEFAULT '',
    requerimientos TEXT NOT NULL DEFAULT '',
    telefono TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    datos_facturacion TEXT NOT NULL DEFAULT '',
    llegada TEXT NOT NULL,
    salida TEXT NOT NULL,
    estado TEXT NOT NULL DEFAULT 'sin_sena'
        CHECK (estado IN ('sin_sena', 'con_sena', 'cancelada')),
    venc_sena TEXT,
    tarifa_total REAL NOT NULL DEFAULT 0,
    moneda TEXT NOT NULL DEFAULT 'ARS' CHECK (moneda IN ('ARS', 'USD')),
    origen TEXT NOT NULL DEFAULT '',
    facturacion TEXT NOT NULL DEFAULT 'pendiente'
        CHECK (facturacion IN ('pendiente', 'facturada', 'no_aplica')),
    nro_factura TEXT NOT NULL DEFAULT '',
    notas TEXT NOT NULL DEFAULT '',
    -- si está cancelada: por qué (ver MOTIVOS_CANCELACION en app.py)
    cancel_motivo TEXT NOT NULL DEFAULT '',
    cancel_nota TEXT NOT NULL DEFAULT '',
    creado_por TEXT NOT NULL DEFAULT '',
    creado TEXT NOT NULL,
    modificado TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_reservas_depto_fechas ON reservas (depto_id, llegada, salida);

CREATE TABLE IF NOT EXISTS pagos (
    id INTEGER PRIMARY KEY,
    reserva_id INTEGER NOT NULL REFERENCES reservas(id),
    fecha TEXT NOT NULL,
    monto REAL NOT NULL,
    metodo TEXT NOT NULL DEFAULT '',
    nota TEXT NOT NULL DEFAULT '',
    creado_por TEXT NOT NULL DEFAULT ''
);

-- Consumos y extras de una reserva (limpieza adicional, cochera, ropa de
-- cama...). Se suman al total y al saldo. Van colgados de una unidad, como
-- los pagos; si esa unidad se quita, pasan a otra de la reserva.
CREATE TABLE IF NOT EXISTS consumos (
    id INTEGER PRIMARY KEY,
    reserva_id INTEGER NOT NULL REFERENCES reservas(id),
    fecha TEXT NOT NULL,
    concepto TEXT NOT NULL,
    cantidad REAL NOT NULL DEFAULT 1,
    precio REAL NOT NULL DEFAULT 0,
    importe REAL NOT NULL DEFAULT 0,
    creado_por TEXT NOT NULL DEFAULT '',
    creado TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_consumos_reserva ON consumos (reserva_id);

-- Archivos adjuntos a una reserva (facturas, comprobantes). El archivo en sí
-- vive en crm/data/adjuntos/; acá queda el registro.
CREATE TABLE IF NOT EXISTS adjuntos (
    id INTEGER PRIMARY KEY,
    reserva_id INTEGER NOT NULL REFERENCES reservas(id),
    archivo TEXT NOT NULL,          -- nombre en disco (generado, único)
    nombre TEXT NOT NULL,           -- nombre original, el que ve el usuario
    tipo TEXT NOT NULL DEFAULT '',  -- content-type
    tamanio INTEGER NOT NULL DEFAULT 0,
    categoria TEXT NOT NULL DEFAULT 'factura',
    subido_por TEXT NOT NULL DEFAULT '',
    subido TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_adjuntos_reserva ON adjuntos (reserva_id);

CREATE TABLE IF NOT EXISTS historial (
    id INTEGER PRIMARY KEY,
    fecha TEXT NOT NULL,
    usuario TEXT NOT NULL,
    accion TEXT NOT NULL,
    entidad TEXT NOT NULL,
    entidad_id INTEGER,
    detalle TEXT NOT NULL DEFAULT ''
);
"""

# ─── inventario real (informe operativo) ────────────────────────────
CAMAS_INDIA = "1 matrimonial + 1 sofá cama + 1 cama nido"

# (nombre, ubicación, publicado, [(unidad, tipología, camas, pax, vendible)])
SEED_COMPLEJOS = [
    ("Carmela", "Playas Doradas", 1, [
        ("Depa 01", "1 dormitorio", "1 matrimonial + 2 sillones", 4, 1),
        ("Depa 02", "1 dormitorio", "1 matrimonial + 2 sillones", 4, 1),
        ("Depa 03", "1 dormitorio", "1 matrimonial + 2 sillones", 4, 1),
        ("Depa 04", "2 dormitorios", "", 0, 0),  # uso interno, no vendible
        ("Depa 05", "2 dormitorios", "1 matrimonial + 3 individuales + 1 sillón", 6, 1),
        ("Depa 06", "2 dormitorios", "2 matrimoniales + 1 sillón", 5, 1),
        ("Depa 07", "2 dormitorios", "1 matrimonial + 2 individuales", 4, 1),
    ]),
    ("El Descanso", "Playas Doradas", 1, [
        ("Mono 01", "Monoambiente", "3 individuales", 3, 1),
        ("Mono 02", "Monoambiente", "1 matrimonial + 1 individual", 3, 1),
        ("Mono 03", "Monoambiente", "1 matrimonial", 2, 1),
        ("Mono 04", "Monoambiente", "1 matrimonial + 1 individual", 3, 1),
        ("Mono 05", "Monoambiente", "1 matrimonial + 1 individual", 3, 1),
        ("Mono 06", "Monoambiente", "1 matrimonial + 1 individual", 3, 1),
        ("Mono 07", "Monoambiente amplio", "1 matrimonial + 3 individuales", 5, 1),
        ("Depa 08", "2 dormitorios", "1 matrimonial + 1 individual", 3, 1),
        ("Depa 09", "2 dormitorios", "1 matrimonial + 2 individuales", 4, 1),
        ("Depa 10", "2 dormitorios", "1 matrimonial + 2 individuales", 4, 1),
        ("Mono 11", "Monoambiente amplio", "1 matrimonial + 2 individuales", 4, 1),
    ]),
    ("Centro de Playa", "Playas Doradas", 1, [
        ("Centro 01", "Monoambiente", "1 matrimonial", 2, 1),
        ("Centro 02", "1 dormitorio", "1 matrimonial", 2, 1),
    ]),
    # Complejo "India", en Las Grutas: seis monoambientes para cuatro
    ("India", "Las Grutas", 1, [
        (f"Mono {n:02d}", "Monoambiente", CAMAS_INDIA, 4, 1) for n in range(1, 7)
    ]),
]

# Estadía mínima por complejo, en noches (los que no figuran: sin mínimo).
# Es orientativa: el formulario de reserva la avisa, pero no impide cargar
# una estadía más corta.
MINIMO_NOCHES = {"India": 3}

# Tarifas NETAS por departamento y por noche, por (complejo, tipología).
# El precio que se cobra es el neto + IVA. Tienen que coincidir con las de
# la web (src/data/complejos.js), que es lo que ve el cliente.
IVA = 0.21
TARIFAS_NETAS = {
    ("Carmela", "1 dormitorio"): 195000,
    ("Carmela", "2 dormitorios"): 220000,
    ("El Descanso", "Monoambiente"): 180000,
    ("El Descanso", "Monoambiente amplio"): 180000,
    ("El Descanso", "2 dormitorios"): 195000,
    ("Centro de Playa", "Monoambiente"): 160000,
    ("Centro de Playa", "1 dormitorio"): 160000,
    ("India", "Monoambiente"): 130000,
}


def tarifa_final(neto):
    """Lo que se le cobra al cliente: neto + IVA, redondeado."""
    return round(neto * (1 + IVA))


# Datos que salen impresos en el voucher. Tienen que coincidir con los de la
# web (src/data/site.js).
NEGOCIO = {
    "nombre": "Punta Norte Deptos",
    "web": "puntanortedeptos.com",
    "email": "reservas@puntanortedeptos.com",  # TODO: la casilla real
    "whatsapp": "+54 9 11 7684-8037",
    "direccion": "Playas Doradas, Sierra Grande, Río Negro, Argentina",
    "check_in": "14:00",
    "check_out": "10:00",
    "cancelacion": "Cancelación flexible: permite cambios hasta 48 horas antes del check-in.",
}


# Claves provisorias: cada uno la cambia al entrar (botón en el panel)
SEED_USUARIOS = [
    ("paula", "Paula", "Paula2026!", "admin"),
    ("juan", "Juan", "Juan2026!", "admin"),
    ("renzo", "Renzo", "Renzo2026!", "operador"),
]


def ahora():
    return dt.datetime.now().isoformat(timespec="seconds")


def conectar():
    os.makedirs(CARPETA_DATOS, exist_ok=True)
    con = sqlite3.connect(RUTA_DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def hash_clave(clave, sal=None):
    sal = sal or secrets.token_hex(16)
    h = hashlib.scrypt(clave.encode(), salt=sal.encode(), n=16384, r=8, p=1).hex()
    return f"{sal}${h}"


def verificar_clave(clave, guardado):
    try:
        sal, h = guardado.split("$")
    except ValueError:
        return False
    calculado = hashlib.scrypt(clave.encode(), salt=sal.encode(), n=16384, r=8, p=1).hex()
    return secrets.compare_digest(calculado, h)


def migrar(con):
    """Agrega columnas nuevas a bases creadas con versiones anteriores."""
    def columnas(tabla):
        return {f["name"] for f in con.execute(f"PRAGMA table_info({tabla})")}

    nuevas = {
        "reservas": [
            ("grupo_id", "TEXT"),
            ("adultos", "INTEGER NOT NULL DEFAULT 1"),
            ("menores", "INTEGER NOT NULL DEFAULT 0"),
            ("edades_menores", "TEXT NOT NULL DEFAULT ''"),
            ("motivo", "TEXT NOT NULL DEFAULT ''"),
            ("mascotas", "TEXT NOT NULL DEFAULT ''"),
            ("requerimientos", "TEXT NOT NULL DEFAULT ''"),
            ("telefono", "TEXT NOT NULL DEFAULT ''"),
            ("email", "TEXT NOT NULL DEFAULT ''"),
            ("datos_facturacion", "TEXT NOT NULL DEFAULT ''"),
            ("cancel_motivo", "TEXT NOT NULL DEFAULT ''"),
            ("cancel_nota", "TEXT NOT NULL DEFAULT ''"),
        ],
        "departamentos": [
            ("tipologia", "TEXT NOT NULL DEFAULT ''"),
            ("camas", "TEXT NOT NULL DEFAULT ''"),
            ("vendible", "INTEGER NOT NULL DEFAULT 1"),
            ("tarifa_neta", "REAL NOT NULL DEFAULT 0"),
        ],
        "complejos": [
            ("publicado", "INTEGER NOT NULL DEFAULT 1"),
            ("minimo_noches", "INTEGER NOT NULL DEFAULT 1"),
        ],
    }
    for tabla, cols in nuevas.items():
        existentes = columnas(tabla)
        for nombre, tipo in cols:
            if nombre not in existentes:
                con.execute(f"ALTER TABLE {tabla} ADD COLUMN {nombre} {tipo}")
    pasar_las_grutas_a_india(con)
    agrupar_reservas_sueltas(con)


def agrupar_reservas_sueltas(con):
    """Toda reserva es un grupo de unidades (filas de `reservas` con el mismo
    grupo_id), aunque tenga una sola. Las viejas de una unidad no tenían
    grupo: se les asigna uno propio."""
    sueltas = con.execute("SELECT id FROM reservas WHERE grupo_id IS NULL OR grupo_id = ''").fetchall()
    for f in sueltas:
        con.execute("UPDATE reservas SET grupo_id = ? WHERE id = ?", (secrets.token_hex(6), f["id"]))
    con.execute("CREATE INDEX IF NOT EXISTS ix_reservas_grupo ON reservas (grupo_id)")
    if sueltas:
        print(f"[db] {len(sueltas)} reserva(s) de una unidad pasaron a tener grupo propio")


def pasar_las_grutas_a_india(con):
    """Una sola vez: el viejo "Las Grutas" (sin publicar, 8 unidades "Depto N"
    sin datos) pasa a ser el complejo India con sus 6 monoambientes.
    Se renombran las unidades en lugar de crear nuevas para no romper
    reservas que ya apunten a ellas; las que sobran quedan inactivas."""
    fila = con.execute("SELECT id FROM complejos WHERE nombre = 'Las Grutas'").fetchone()
    if not fila:
        return
    cid = fila["id"]
    con.execute(
        "UPDATE complejos SET nombre = 'India', ubicacion = 'Las Grutas', publicado = 1 WHERE id = ?",
        (cid,),
    )
    deptos = con.execute(
        "SELECT id FROM departamentos WHERE complejo_id = ? ORDER BY id", (cid,)
    ).fetchall()
    for n, d in enumerate(deptos, start=1):
        if n <= 6:
            con.execute(
                """UPDATE departamentos SET nombre = ?, tipologia = 'Monoambiente', camas = ?,
                     capacidad = 4, vendible = 1, activo = 1, tarifa_neta = 0, notas = ''
                   WHERE id = ?""",
                (f"Mono {n:02d}", CAMAS_INDIA, d["id"]),
            )
        else:
            con.execute(
                "UPDATE departamentos SET activo = 0, notas = 'Baja: India tiene 6 unidades' WHERE id = ?",
                (d["id"],),
            )
    # faltaban unidades (la base vieja tenía menos de 6): se agregan
    for n in range(len(deptos) + 1, 7):
        con.execute(
            """INSERT INTO departamentos (complejo_id, nombre, tipologia, camas, capacidad, vendible, notas)
               VALUES (?, ?, 'Monoambiente', ?, 4, 1, '')""",
            (cid, f"Mono {n:02d}", CAMAS_INDIA),
        )
    print("[db] Las Grutas pasó a ser el complejo India (6 monoambientes)")


def cargar_tarifas(con, forzar=False):
    """Copia TARIFAS_NETAS a los departamentos. Por defecto solo completa los
    que están en cero, para no pisar un ajuste hecho a mano en la base."""
    cambiados = 0
    for d in con.execute(
        """SELECT d.id, d.tipologia, d.tarifa_neta, c.nombre AS complejo
           FROM departamentos d JOIN complejos c ON c.id = d.complejo_id"""
    ).fetchall():
        if d["tarifa_neta"] and not forzar:
            continue
        neto = TARIFAS_NETAS.get((d["complejo"], d["tipologia"]))
        if neto and neto != d["tarifa_neta"]:
            con.execute("UPDATE departamentos SET tarifa_neta = ? WHERE id = ?", (neto, d["id"]))
            cambiados += 1
    return cambiados


def inicializar():
    """Crea el esquema y los datos iniciales si la base está vacía."""
    con = conectar()
    con.executescript(ESQUEMA)
    migrar(con)

    if con.execute("SELECT count(*) FROM complejos").fetchone()[0] == 0:
        for nombre, ubicacion, publicado, unidades in SEED_COMPLEJOS:
            cur = con.execute(
                "INSERT INTO complejos (nombre, ubicacion, publicado) VALUES (?, ?, ?)",
                (nombre, ubicacion, publicado),
            )
            for unidad, tipologia, camas, pax, vendible in unidades:
                con.execute(
                    """INSERT INTO departamentos
                         (complejo_id, nombre, tipologia, camas, capacidad, vendible, notas)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (cur.lastrowid, unidad, tipologia, camas, pax, vendible,
                     "Uso interno" if not vendible else ""),
                )

    if con.execute("SELECT count(*) FROM usuarios").fetchone()[0] == 0:
        for usuario, nombre, clave, rol in SEED_USUARIOS:
            con.execute(
                "INSERT INTO usuarios (usuario, nombre, clave_hash, rol, creado) VALUES (?, ?, ?, ?, ?)",
                (usuario, nombre, hash_clave(clave), rol, ahora()),
            )
        print("Usuarios creados con claves provisorias:")
        for usuario, _, clave, rol in SEED_USUARIOS:
            print(f"  {usuario} / {clave}  ({rol})")
        print("Cada uno debe cambiarla al entrar.")

    cargar_tarifas(con)
    for nombre, minimo in MINIMO_NOCHES.items():
        con.execute("UPDATE complejos SET minimo_noches = ? WHERE nombre = ?", (minimo, nombre))
    con.commit()
    con.close()


if __name__ == "__main__":
    import sys

    if "--tarifas" in sys.argv:
        # vuelve a aplicar TARIFAS_NETAS pisando lo que haya
        con = conectar()
        n = cargar_tarifas(con, forzar=True)
        con.commit()
        con.close()
        print(f"Tarifas actualizadas en {n} departamentos.")
    else:
        inicializar()
        print(f"Base lista en {RUTA_DB}")
