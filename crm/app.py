"""
API del CRM Punta Norte — FastAPI + SQLite.
En dev:  uvicorn app:app --port 8091 --reload   (desde crm/)
Astro (npm run dev) proxea /api/admin a este puerto.
"""

import datetime as dt
import os
import secrets

from fastapi import (Cookie, Depends, FastAPI, File, Form, HTTPException,
                     Response, UploadFile)
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

import db
import disponibilidad as disponibilidad_pdf
import exportar
import sheets
import voucher

app = FastAPI(title="CRM Punta Norte", docs_url=None, redoc_url=None)
db.inicializar()

DIAS_SESION = 14

# En el VPS (HTTPS) la cookie de sesión tiene que viajar solo por TLS.
# En desarrollo (http://localhost) hay que dejarlo en false o no entra.
COOKIE_SEGURA = os.environ.get("COOKIE_SEGURA", "").lower() in ("1", "true", "si", "sí")
ESTADOS = db.ESTADOS
TIPOS = db.TIPOS
# tipos que ocupan la unidad sin ser una venta
NO_VENTA = ("bloqueo", "interna", "mantenimiento")


def hoy_iso():
    return dt.date.today().isoformat()


# ────────────────────────────────────────────────────────── auth

def usuario_actual(sesion: str | None = Cookie(default=None)):
    if not sesion:
        raise HTTPException(401, "Sin sesión")
    con = db.conectar()
    fila = con.execute(
        """SELECT u.id, u.usuario, u.nombre, u.rol FROM sesiones s
           JOIN usuarios u ON u.id = s.usuario_id
           WHERE s.token = ? AND s.vence > ? AND u.activo = 1""",
        (sesion, db.ahora()),
    ).fetchone()
    con.close()
    if not fila:
        raise HTTPException(401, "Sesión vencida")
    return dict(fila)


def solo_admin(u=Depends(usuario_actual)):
    if u["rol"] != "admin":
        raise HTTPException(403, "Solo para administradores")
    return u


class Login(BaseModel):
    usuario: str
    clave: str


@app.post("/api/admin/login")
def login(datos: Login, respuesta: Response):
    con = db.conectar()
    fila = con.execute(
        "SELECT * FROM usuarios WHERE usuario = ? AND activo = 1", (datos.usuario.strip(),)
    ).fetchone()
    if not fila or not db.verificar_clave(datos.clave, fila["clave_hash"]):
        con.close()
        raise HTTPException(401, "Usuario o clave incorrectos")
    token = secrets.token_urlsafe(32)
    vence = (dt.datetime.now() + dt.timedelta(days=DIAS_SESION)).isoformat(timespec="seconds")
    con.execute("DELETE FROM sesiones WHERE vence < ?", (db.ahora(),))
    con.execute(
        "INSERT INTO sesiones (token, usuario_id, creado, vence) VALUES (?, ?, ?, ?)",
        (token, fila["id"], db.ahora(), vence),
    )
    con.commit()
    con.close()
    respuesta.set_cookie(
        "sesion", token, httponly=True, samesite="lax", secure=COOKIE_SEGURA,
        max_age=DIAS_SESION * 86400, path="/",
    )
    return {"usuario": fila["usuario"], "nombre": fila["nombre"], "rol": fila["rol"]}


@app.post("/api/admin/logout")
def logout(respuesta: Response, sesion: str | None = Cookie(default=None)):
    if sesion:
        con = db.conectar()
        con.execute("DELETE FROM sesiones WHERE token = ?", (sesion,))
        con.commit()
        con.close()
    respuesta.delete_cookie("sesion", path="/")
    return {"ok": True}


@app.get("/api/admin/me")
def me(u=Depends(usuario_actual)):
    return u


class CambioClave(BaseModel):
    actual: str
    nueva: str = Field(min_length=6)


@app.post("/api/admin/mi-clave")
def cambiar_clave(datos: CambioClave, u=Depends(usuario_actual)):
    con = db.conectar()
    fila = con.execute("SELECT clave_hash FROM usuarios WHERE id = ?", (u["id"],)).fetchone()
    if not db.verificar_clave(datos.actual, fila["clave_hash"]):
        con.close()
        raise HTTPException(400, "La clave actual no es correcta")
    con.execute("UPDATE usuarios SET clave_hash = ? WHERE id = ?", (db.hash_clave(datos.nueva), u["id"]))
    con.commit()
    con.close()
    return {"ok": True}


# ────────────────────────────────────────────────────────── helpers

def registrar(con, usuario, accion, entidad, entidad_id, detalle=""):
    con.execute(
        "INSERT INTO historial (fecha, usuario, accion, entidad, entidad_id, detalle) VALUES (?, ?, ?, ?, ?, ?)",
        (db.ahora(), usuario, accion, entidad, entidad_id, detalle),
    )


def validar_fechas(llegada, salida):
    try:
        f1, f2 = dt.date.fromisoformat(llegada), dt.date.fromisoformat(salida)
    except ValueError:
        raise HTTPException(400, "Fechas inválidas (formato YYYY-MM-DD)")
    if f2 <= f1:
        raise HTTPException(400, "La salida debe ser posterior a la llegada")


def deptos_libres(con, complejo_id, llegada, salida, excluir_id=None, pax=0, tipologia=""):
    """Departamentos de un complejo sin ninguna reserva/bloqueo que pise el rango.
    Con `tipologia`, solo los de ese tipo (ej. "2 dormitorios")."""
    libres = [
        dict(f)
        for f in con.execute(
            """SELECT d.id, d.nombre, d.tipologia, d.camas, d.capacidad,
                      d.tarifa_neta FROM departamentos d
               WHERE d.complejo_id = ? AND d.activo = 1 AND d.vendible = 1
                 AND d.capacidad >= ?
                 AND NOT EXISTS (
                     SELECT 1 FROM reservas r
                     WHERE r.depto_id = d.id AND r.estado != 'cancelada' AND r.id != ?
                       AND r.llegada < ? AND r.salida > ?)
               ORDER BY d.id""",
            (complejo_id, pax, excluir_id or 0, salida, llegada),
        )
    ]
    if tipologia:
        libres = [d for d in libres if d["tipologia"] == tipologia]
    return libres


def chequear_solapamiento(con, depto_id, llegada, salida, excluir_id=None):
    """El día de salida queda libre: hay choque si llegada < otra.salida y salida > otra.llegada."""
    filas = con.execute(
        """SELECT r.id, r.huesped, r.llegada, r.salida, r.tipo FROM reservas r
           WHERE r.depto_id = ? AND r.estado != 'cancelada' AND r.id != ?
             AND r.llegada < ? AND r.salida > ?""",
        (depto_id, excluir_id or 0, salida, llegada),
    ).fetchall()
    if filas:
        f = filas[0]
        quien = f["huesped"] or (f["tipo"] if f["tipo"] in NO_VENTA else f"reserva #{f['id']}")
        raise HTTPException(
            409,
            f"El departamento ya está ocupado del {f['llegada']} al {f['salida']} ({quien}, #{f['id']})",
        )


def fila_reserva(con, fila):
    r = dict(fila)
    r["pagado"] = con.execute(
        "SELECT COALESCE(SUM(monto), 0) FROM pagos WHERE reserva_id = ?", (r["id"],)
    ).fetchone()[0]
    r["saldo"] = round(r["tarifa_total"] - r["pagado"], 2)
    return r


CONSULTA_RESERVAS = """
    SELECT r.*, d.nombre AS depto, d.tipologia, d.camas, d.capacidad,
           c.nombre AS complejo, c.id AS complejo_id,
           e.nombre AS empresa
    FROM reservas r
    JOIN departamentos d ON d.id = r.depto_id
    JOIN complejos c ON c.id = d.complejo_id
    LEFT JOIN empresas e ON e.id = r.empresa_id
"""


def sincronizar(ids=None, grupo_id=None, fechas_extra=()):
    """Manda a la planilla las reservas tocadas. Nunca corta la respuesta:
    si Google falla, queda el aviso en el log y el CRM sigue andando.
    `fechas_extra` son las fechas que tenía la reserva antes de editarla,
    para repintar también el mes del que se fue."""
    if not sheets.configurado():
        return
    try:
        con = db.conectar()
        if grupo_id:
            filas = con.execute(
                CONSULTA_RESERVAS + " WHERE r.grupo_id = ?", (grupo_id,)
            ).fetchall()
        else:
            marcas = ",".join("?" * len(ids or []))
            if not marcas:
                con.close()
                return
            filas = con.execute(
                CONSULTA_RESERVAS + f" WHERE r.id IN ({marcas})", list(ids)
            ).fetchall()
        datos = [fila_reserva(con, f) for f in filas]
        con.close()
        sheets.sincronizar_en_segundo_plano(datos, fechas_extra=fechas_extra)
    except Exception as e:  # la planilla nunca debe romper una reserva
        print(f"[sheets] error al preparar la sincronizacion: {e}")


# ────────────────────────────────────────────────────────── hoy / panel

@app.get("/api/admin/hoy")
def hoy(u=Depends(usuario_actual)):
    con = db.conectar()
    h = hoy_iso()
    manana = (dt.date.today() + dt.timedelta(days=1)).isoformat()

    def lista(cond, params):
        return [
            fila_reserva(con, f)
            for f in con.execute(
                CONSULTA_RESERVAS + f" WHERE r.estado != 'cancelada' AND r.tipo = 'reserva' AND {cond}"
                " ORDER BY c.id, d.nombre",
                params,
            )
        ]

    llegadas = lista("r.llegada = ?", (h,))
    salidas = lista("r.salida = ?", (h,))
    en_casa = lista("r.llegada <= ? AND r.salida > ?", (h, h))
    llegadas_manana = lista("r.llegada = ?", (manana,))

    ocupacion = con.execute(
        """SELECT c.id, c.nombre, c.ubicacion, count(d.id) AS total,
                  COALESCE(SUM(EXISTS (
                      SELECT 1 FROM reservas r WHERE r.depto_id = d.id
                        AND r.estado != 'cancelada' AND r.llegada <= ? AND r.salida > ?
                  )), 0) AS ocupados
           FROM complejos c JOIN departamentos d ON d.complejo_id = c.id AND d.activo = 1
           GROUP BY c.id ORDER BY c.id""",
        (h, h),
    ).fetchall()

    # alertas: señas vencidas, check-ins próximos sin seña, sin facturar finalizadas
    senas_vencidas = [
        fila_reserva(con, f)
        for f in con.execute(
            CONSULTA_RESERVAS
            + " WHERE r.estado = 'sin_sena' AND r.venc_sena IS NOT NULL AND r.venc_sena < ? AND r.salida >= ?",
            (h, h),
        )
    ]
    llegan_sin_sena = [
        fila_reserva(con, f)
        for f in con.execute(
            CONSULTA_RESERVAS + " WHERE r.estado = 'sin_sena' AND r.tipo='reserva' AND r.llegada BETWEEN ? AND ?",
            (h, (dt.date.today() + dt.timedelta(days=7)).isoformat()),
        )
    ]
    sin_facturar = [
        fila_reserva(con, f)
        for f in con.execute(
            CONSULTA_RESERVAS
            + " WHERE r.facturacion = 'pendiente' AND r.estado != 'cancelada' AND r.tipo='reserva' AND r.salida < ?",
            (h,),
        )
    ]
    con.close()
    return {
        "fecha": h,
        "llegadas": llegadas,
        "salidas": salidas,
        "en_casa": en_casa,
        "llegadas_manana": llegadas_manana,
        "ocupacion": [dict(f) for f in ocupacion],
        "alertas": {
            "senas_vencidas": senas_vencidas,
            "llegan_sin_sena": llegan_sin_sena,
            "sin_facturar": sin_facturar,
        },
    }


# ────────────────────────────────────────────────────────── plano

@app.get("/api/admin/plano")
def plano(desde: str, hasta: str, u=Depends(usuario_actual)):
    con = db.conectar()
    complejos = []
    for c in con.execute("SELECT * FROM complejos ORDER BY id"):
        deptos = con.execute(
            "SELECT id, nombre, tipologia, camas, capacidad, vendible FROM departamentos "
            "WHERE complejo_id = ? AND activo = 1 ORDER BY id",
            (c["id"],),
        ).fetchall()
        complejos.append({**dict(c), "deptos": [dict(d) for d in deptos]})
    reservas = [
        fila_reserva(con, f)
        for f in con.execute(
            CONSULTA_RESERVAS + " WHERE r.estado != 'cancelada' AND r.llegada < ? AND r.salida > ?",
            (hasta, desde),
        )
    ]
    con.close()
    return {"complejos": complejos, "reservas": reservas}


# ────────────────────────────────────────────────────────── disponibilidad

@app.get("/api/admin/disponibilidad")
def disponibilidad(desde: str, hasta: str, excluir: int = 0, pax: int = 0, u=Depends(usuario_actual)):
    """Cuántas unidades quedan libres en cada complejo para el rango pedido."""
    validar_fechas(desde, hasta)
    con = db.conectar()
    salida = []
    for c in con.execute("SELECT * FROM complejos ORDER BY id"):
        total = con.execute(
            "SELECT count(*) FROM departamentos WHERE complejo_id = ? AND activo = 1", (c["id"],)
        ).fetchone()[0]
        libres = deptos_libres(con, c["id"], desde, hasta, excluir_id=excluir, pax=pax)
        salida.append(
            {
                "id": c["id"],
                "nombre": c["nombre"],
                "ubicacion": c["ubicacion"],
                "total": total,
                "libres": len(libres),
                "deptos_libres": libres,
            }
        )
    con.close()
    return salida


# ────────────────────────────────────────────────────────── reservas

class ReservaDatos(BaseModel):
    tipo: str = "reserva"
    depto_id: int
    empresa_id: int | None = None
    huesped: str = ""
    adultos: int = 1
    menores: int = 0
    edades_menores: str = ""
    motivo: str = ""
    mascotas: str = ""
    requerimientos: str = ""
    telefono: str = ""
    email: str = ""
    datos_facturacion: str = ""
    llegada: str
    salida: str
    estado: str = "sin_sena"
    venc_sena: str | None = None
    tarifa_total: float = 0
    moneda: str = "ARS"
    origen: str = ""
    facturacion: str = "pendiente"
    nro_factura: str = ""
    notas: str = ""


@app.get("/api/admin/reservas")
def listar_reservas(
    q: str = "",
    estado: str = "",
    complejo_id: int = 0,
    desde: str = "",
    hasta: str = "",
    canceladas: int = 0,
    u=Depends(usuario_actual),
):
    con = db.conectar()
    cond, params = ["1=1"], []
    if not canceladas:
        cond.append("r.estado != 'cancelada'")
    if q:
        cond.append("(r.huesped LIKE ? OR e.nombre LIKE ? OR CAST(r.id AS TEXT) = ?)")
        params += [f"%{q}%", f"%{q}%", q]
    if estado:
        cond.append("r.estado = ?")
        params.append(estado)
    if complejo_id:
        cond.append("c.id = ?")
        params.append(complejo_id)
    if desde:
        cond.append("r.salida > ?")
        params.append(desde)
    if hasta:
        cond.append("r.llegada < ?")
        params.append(hasta)
    filas = con.execute(
        CONSULTA_RESERVAS + " WHERE " + " AND ".join(cond) + " ORDER BY r.llegada DESC LIMIT 500",
        params,
    ).fetchall()
    datos = [fila_reserva(con, f) for f in filas]
    con.close()
    return datos


@app.get("/api/admin/reservas/{rid}")
def detalle_reserva(rid: int, u=Depends(usuario_actual)):
    con = db.conectar()
    fila = con.execute(CONSULTA_RESERVAS + " WHERE r.id = ?", (rid,)).fetchone()
    if not fila:
        con.close()
        raise HTTPException(404, "Reserva inexistente")
    r = fila_reserva(con, fila)
    r["pagos"] = [
        dict(p)
        for p in con.execute("SELECT * FROM pagos WHERE reserva_id = ? ORDER BY fecha", (rid,))
    ]
    r["adjuntos"] = adjuntos_de(con, [rid])
    # si forma parte de un grupo (varias unidades reservadas juntas), sumar el conjunto
    if r.get("grupo_id"):
        hermanos = [
            fila_reserva(con, f)
            for f in con.execute(
                CONSULTA_RESERVAS + " WHERE r.grupo_id = ? AND r.estado != 'cancelada' ORDER BY r.id",
                (r["grupo_id"],),
            )
        ]
        r["grupo"] = {
            "cantidad": len(hermanos),
            "deptos": [f"{h['complejo']} · {h['depto']}" for h in hermanos],
            "ids": [h["id"] for h in hermanos],
            "tarifa_total": round(sum(h["tarifa_total"] for h in hermanos), 2),
            "pagado": round(sum(h["pagado"] for h in hermanos), 2),
            "saldo": round(sum(h["saldo"] for h in hermanos), 2),
        }
    con.close()
    return r


def validar_reserva(datos: ReservaDatos):
    validar_fechas(datos.llegada, datos.salida)
    if datos.estado not in ESTADOS:
        raise HTTPException(400, "Estado inválido")
    if datos.tipo not in TIPOS:
        raise HTTPException(400, "Tipo inválido")
    if datos.tipo == "reserva" and not datos.huesped.strip():
        raise HTTPException(400, "Falta el nombre del huésped o referencia")


class ReservaNueva(ReservaDatos):
    """Alta: se elige el complejo y cuántas unidades; el depto se asigna solo.
    depto_ids permite elegir unidades puntuales (y depto_id sigue andando)."""
    depto_id: int = 0
    complejo_id: int | None = None
    cantidad: int = Field(default=1, ge=1, le=22)
    depto_ids: list[int] = []
    # asignación automática: solo unidades de este tipo ("" = cualquiera)
    tipologia: str = ""
    # true = cada unidad cobra su propia tarifa (noches x tarifa + IVA).
    # false = se reparte en partes iguales el total que escribió el operador.
    tarifa_automatica: bool = False


def repartir(total, n):
    """Divide el total entre n unidades sin perder centavos en el redondeo."""
    if n <= 1:
        return [round(total, 2)]
    parte = round(total / n, 2)
    partes = [parte] * (n - 1)
    return partes + [round(total - parte * (n - 1), 2)]


@app.post("/api/admin/reservas")
def crear_reserva(datos: ReservaNueva, u=Depends(usuario_actual)):
    validar_fechas(datos.llegada, datos.salida)
    if datos.estado not in ESTADOS:
        raise HTTPException(400, "Estado inválido")
    if datos.tipo not in TIPOS:
        raise HTTPException(400, "Tipo inválido")
    if datos.tipo == "reserva" and not datos.huesped.strip():
        raise HTTPException(400, "Falta el nombre del huésped o referencia")

    con = db.conectar()
    try:
        return _crear_reserva(con, datos, u)
    finally:
        con.close()


def _crear_reserva(con, datos, u):
    # se toma la escritura antes de mirar la disponibilidad: si dos personas
    # cargan a la vez la misma unidad, la segunda espera y ve el choque
    con.execute("BEGIN IMMEDIATE")

    # 1) qué unidades se usan: las elegidas a mano, o las primeras libres del complejo
    elegidos = datos.depto_ids or ([datos.depto_id] if datos.depto_id else [])
    if elegidos:
        for did in elegidos:
            chequear_solapamiento(con, did, datos.llegada, datos.salida)
    elif datos.complejo_id:
        libres = deptos_libres(con, datos.complejo_id, datos.llegada, datos.salida,
                               tipologia=datos.tipologia)
        if len(libres) < datos.cantidad:
            nombre = con.execute(
                "SELECT nombre FROM complejos WHERE id = ?", (datos.complejo_id,)
            ).fetchone()
            con.close()
            del_tipo = f" de tipo {datos.tipologia}" if datos.tipologia else ""
            raise HTTPException(
                409,
                f"No alcanza la disponibilidad: pediste {datos.cantidad}{del_tipo} "
                f"y en {nombre['nombre'] if nombre else 'el complejo'} quedan {len(libres)} "
                f"libres entre el {datos.llegada} y el {datos.salida}.",
            )
        elegidos = [d["id"] for d in libres[: datos.cantidad]]
    else:
        con.close()
        raise HTTPException(400, "Elegí un complejo o al menos un departamento")

    # 2) una fila por unidad, todas con el mismo grupo
    grupo = secrets.token_hex(6) if len(elegidos) > 1 else None
    if datos.tarifa_automatica and datos.tipo == "reserva":
        # cada unidad cobra lo suyo: un monoambiente y un dos ambientes del
        # mismo grupo no valen lo mismo, así que repartir en partes iguales
        # daría mal el detalle por unidad
        noches = (dt.date.fromisoformat(datos.salida)
                  - dt.date.fromisoformat(datos.llegada)).days
        montos = []
        for did in elegidos:
            neto = con.execute(
                "SELECT tarifa_neta FROM departamentos WHERE id = ?", (did,)
            ).fetchone()[0]
            montos.append(float(db.tarifa_final(neto) * noches))
    else:
        montos = repartir(datos.tarifa_total, len(elegidos))
    ids = []
    for did, monto in zip(elegidos, montos):
        cur = con.execute(
            """INSERT INTO reservas (grupo_id, tipo, depto_id, empresa_id, huesped, adultos, menores, edades_menores, motivo, mascotas, requerimientos, telefono, email, datos_facturacion,
                 llegada, salida, estado, venc_sena, tarifa_total, moneda, origen, facturacion,
                 nro_factura, notas, creado_por, creado, modificado)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (grupo, datos.tipo, did, datos.empresa_id, datos.huesped.strip(), datos.adultos, datos.menores, datos.edades_menores, datos.motivo, datos.mascotas, datos.requerimientos, datos.telefono, datos.email, datos.datos_facturacion,
             datos.llegada, datos.salida, datos.estado, datos.venc_sena, monto,
             datos.moneda, datos.origen, datos.facturacion, datos.nro_factura, datos.notas,
             u["usuario"], db.ahora(), db.ahora()),
        )
        ids.append(cur.lastrowid)
    registrar(con, u["usuario"], "crear", "reserva", ids[0],
              f"{datos.huesped or datos.tipo} {datos.llegada}→{datos.salida} "
              f"({len(ids)} depto/s)")
    con.commit()
    con.close()
    sincronizar(ids=ids)
    return {"grupo_id": grupo, "ids": ids, "reserva": detalle_reserva(ids[0], u)}


@app.put("/api/admin/reservas/{rid}")
def editar_reserva(rid: int, datos: ReservaDatos, u=Depends(usuario_actual)):
    validar_reserva(datos)
    con = db.conectar()
    try:
        return _editar_reserva(con, rid, datos, u)
    finally:
        con.close()


def _editar_reserva(con, rid, datos, u):
    con.execute("BEGIN IMMEDIATE")  # mismo motivo que en el alta
    previa = con.execute(
        "SELECT llegada, salida FROM reservas WHERE id = ?", (rid,)
    ).fetchone()
    if not previa:
        con.close()
        raise HTTPException(404, "Reserva inexistente")
    # si cambian las fechas hay que repintar también el mes original
    fechas_previas = (previa["llegada"], previa["salida"])
    chequear_solapamiento(con, datos.depto_id, datos.llegada, datos.salida, excluir_id=rid)
    con.execute(
        """UPDATE reservas SET tipo=?, depto_id=?, empresa_id=?, huesped=?,
             adultos=?, menores=?, edades_menores=?, motivo=?, mascotas=?, requerimientos=?,
             telefono=?, email=?, datos_facturacion=?,
             llegada=?, salida=?, estado=?, venc_sena=?, tarifa_total=?, moneda=?, origen=?,
             facturacion=?, nro_factura=?, notas=?, modificado=? WHERE id=?""",
        (datos.tipo, datos.depto_id, datos.empresa_id, datos.huesped.strip(), datos.adultos, datos.menores, datos.edades_menores, datos.motivo, datos.mascotas, datos.requerimientos, datos.telefono, datos.email, datos.datos_facturacion,
         datos.llegada, datos.salida, datos.estado, datos.venc_sena, datos.tarifa_total,
         datos.moneda, datos.origen, datos.facturacion, datos.nro_factura, datos.notas,
         db.ahora(), rid),
    )
    registrar(con, u["usuario"], "editar", "reserva", rid,
              f"{datos.huesped} {datos.llegada}→{datos.salida} [{datos.estado}]")
    con.commit()
    con.close()
    sincronizar(ids=[rid], fechas_extra=fechas_previas)
    return detalle_reserva(rid, u)


@app.post("/api/admin/reservas/{rid}/cancelar")
def cancelar_reserva(rid: int, u=Depends(usuario_actual)):
    con = db.conectar()
    if not con.execute("SELECT 1 FROM reservas WHERE id = ?", (rid,)).fetchone():
        con.close()
        raise HTTPException(404, "Reserva inexistente")
    con.execute("UPDATE reservas SET estado='cancelada', modificado=? WHERE id=?", (db.ahora(), rid))
    registrar(con, u["usuario"], "cancelar", "reserva", rid)
    con.commit()
    con.close()
    sincronizar(ids=[rid])
    return {"ok": True}


# ────────────────────────────────────────────────────────── pagos

class PagoDatos(BaseModel):
    fecha: str
    monto: float = Field(gt=0)
    metodo: str = ""
    nota: str = ""


@app.post("/api/admin/reservas/{rid}/pagos")
def agregar_pago(rid: int, datos: PagoDatos, u=Depends(usuario_actual)):
    con = db.conectar()
    if not con.execute("SELECT 1 FROM reservas WHERE id = ?", (rid,)).fetchone():
        con.close()
        raise HTTPException(404, "Reserva inexistente")
    con.execute(
        "INSERT INTO pagos (reserva_id, fecha, monto, metodo, nota, creado_por) VALUES (?, ?, ?, ?, ?, ?)",
        (rid, datos.fecha, datos.monto, datos.metodo, datos.nota, u["usuario"]),
    )
    registrar(con, u["usuario"], "pago", "reserva", rid, f"{datos.monto} ({datos.metodo})")
    con.commit()
    con.close()
    sincronizar(ids=[rid])
    return detalle_reserva(rid, u)


@app.post("/api/admin/grupos/{grupo_id}/pagos")
def agregar_pago_grupo(grupo_id: str, datos: PagoDatos, u=Depends(usuario_actual)):
    """Un pago del grupo se reparte proporcionalmente entre sus unidades."""
    con = db.conectar()
    filas = con.execute(
        "SELECT id FROM reservas WHERE grupo_id = ? AND estado != 'cancelada' ORDER BY id",
        (grupo_id,),
    ).fetchall()
    if not filas:
        con.close()
        raise HTTPException(404, "Grupo inexistente")
    for rid, monto in zip([f["id"] for f in filas], repartir(datos.monto, len(filas))):
        con.execute(
            "INSERT INTO pagos (reserva_id, fecha, monto, metodo, nota, creado_por) VALUES (?, ?, ?, ?, ?, ?)",
            (rid, datos.fecha, monto, datos.metodo, datos.nota, u["usuario"]),
        )
    registrar(con, u["usuario"], "pago grupo", "reserva", filas[0]["id"],
              f"{datos.monto} en {len(filas)} deptos ({datos.metodo})")
    con.commit()
    primera = filas[0]["id"]
    con.close()
    sincronizar(grupo_id=grupo_id)
    return detalle_reserva(primera, u)


@app.post("/api/admin/grupos/{grupo_id}/cancelar")
def cancelar_grupo(grupo_id: str, u=Depends(usuario_actual)):
    con = db.conectar()
    filas = con.execute("SELECT id FROM reservas WHERE grupo_id = ?", (grupo_id,)).fetchall()
    if not filas:
        con.close()
        raise HTTPException(404, "Grupo inexistente")
    con.execute(
        "UPDATE reservas SET estado='cancelada', modificado=? WHERE grupo_id=?",
        (db.ahora(), grupo_id),
    )
    registrar(con, u["usuario"], "cancelar grupo", "reserva", filas[0]["id"],
              f"{len(filas)} deptos")
    con.commit()
    con.close()
    sincronizar(grupo_id=grupo_id)
    return {"ok": True, "canceladas": len(filas)}


@app.delete("/api/admin/pagos/{pid}")
def borrar_pago(pid: int, u=Depends(solo_admin)):
    con = db.conectar()
    fila = con.execute("SELECT * FROM pagos WHERE id = ?", (pid,)).fetchone()
    if not fila:
        con.close()
        raise HTTPException(404, "Pago inexistente")
    con.execute("DELETE FROM pagos WHERE id = ?", (pid,))
    registrar(con, u["usuario"], "borrar pago", "reserva", fila["reserva_id"], f"{fila['monto']}")
    con.commit()
    con.close()
    return {"ok": True}


# ────────────────────────────────────────────────────────── empresas

class EmpresaDatos(BaseModel):
    nombre: str = Field(min_length=1)
    cuit: str = ""
    contacto: str = ""
    telefono: str = ""
    email: str = ""
    cond_iva: str = ""
    limite_credito: float = 0
    notas: str = ""


@app.get("/api/admin/empresas")
def listar_empresas(u=Depends(usuario_actual)):
    con = db.conectar()
    filas = con.execute(
        """SELECT e.*,
              (SELECT COALESCE(SUM(r.tarifa_total), 0) - COALESCE((
                   SELECT SUM(p.monto) FROM pagos p
                   JOIN reservas r2 ON r2.id = p.reserva_id
                   WHERE r2.empresa_id = e.id AND r2.estado != 'cancelada'), 0)
               FROM reservas r WHERE r.empresa_id = e.id AND r.estado != 'cancelada') AS saldo,
              (SELECT count(*) FROM reservas r WHERE r.empresa_id = e.id AND r.estado != 'cancelada') AS reservas
           FROM empresas e ORDER BY e.nombre""",
    ).fetchall()
    con.close()
    return [dict(f) for f in filas]


@app.post("/api/admin/empresas")
def crear_empresa(datos: EmpresaDatos, u=Depends(usuario_actual)):
    con = db.conectar()
    cur = con.execute(
        """INSERT INTO empresas (nombre, cuit, contacto, telefono, email, cond_iva,
             limite_credito, notas, creado) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (datos.nombre.strip(), datos.cuit, datos.contacto, datos.telefono, datos.email,
         datos.cond_iva, datos.limite_credito, datos.notas, db.ahora()),
    )
    registrar(con, u["usuario"], "crear", "empresa", cur.lastrowid, datos.nombre)
    con.commit()
    eid = cur.lastrowid
    fila = con.execute("SELECT * FROM empresas WHERE id = ?", (eid,)).fetchone()
    con.close()
    return dict(fila)


@app.put("/api/admin/empresas/{eid}")
def editar_empresa(eid: int, datos: EmpresaDatos, u=Depends(usuario_actual)):
    con = db.conectar()
    if not con.execute("SELECT 1 FROM empresas WHERE id = ?", (eid,)).fetchone():
        con.close()
        raise HTTPException(404, "Empresa inexistente")
    con.execute(
        """UPDATE empresas SET nombre=?, cuit=?, contacto=?, telefono=?, email=?, cond_iva=?,
             limite_credito=?, notas=? WHERE id=?""",
        (datos.nombre.strip(), datos.cuit, datos.contacto, datos.telefono, datos.email,
         datos.cond_iva, datos.limite_credito, datos.notas, eid),
    )
    registrar(con, u["usuario"], "editar", "empresa", eid, datos.nombre)
    con.commit()
    fila = con.execute("SELECT * FROM empresas WHERE id = ?", (eid,)).fetchone()
    con.close()
    return dict(fila)


# ────────────────────────────────────────────────────────── varios

@app.get("/api/admin/departamentos")
def listar_departamentos(u=Depends(usuario_actual)):
    con = db.conectar()
    filas = con.execute(
        """SELECT d.*, c.nombre AS complejo, c.ubicacion FROM departamentos d
           JOIN complejos c ON c.id = d.complejo_id WHERE d.activo = 1 ORDER BY c.id, d.id"""
    ).fetchall()
    con.close()
    return [dict(f) for f in filas]


@app.get("/api/admin/historial")
def ver_historial(u=Depends(solo_admin)):
    con = db.conectar()
    filas = con.execute("SELECT * FROM historial ORDER BY id DESC LIMIT 300").fetchall()
    con.close()
    return [dict(f) for f in filas]


# ────────────────────────────────────────────────────────── exportar

def _datos_export(desde, hasta, canceladas, complejo_id):
    validar_fechas(desde, hasta)
    con = db.conectar()
    try:
        d = exportar.datos(con, CONSULTA_RESERVAS, fila_reserva,
                           desde, hasta, bool(canceladas), complejo_id)
    finally:
        con.close()
    return d, exportar.resumen(d)


@app.get("/api/admin/export/excel")
def export_excel(desde: str, hasta: str, canceladas: int = 0, complejo_id: int = 0,
                 u=Depends(usuario_actual)):
    """Un libro con tres hojas: Resumen, Reservas y Plano de ocupación."""
    d, res = _datos_export(desde, hasta, canceladas, complejo_id)
    archivo = exportar.excel(d, res)
    nombre = f"punta-norte_{desde}_a_{hasta}.xlsx"
    return StreamingResponse(
        archivo,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )


@app.get("/api/admin/export/informe", response_class=HTMLResponse)
def export_informe(desde: str, hasta: str, canceladas: int = 0, complejo_id: int = 0,
                   u=Depends(usuario_actual)):
    """Informe imprimible: se guarda como PDF desde el navegador."""
    d, res = _datos_export(desde, hasta, canceladas, complejo_id)
    return HTMLResponse(exportar.informe_html(d, res))


@app.get("/api/admin/export/disponibilidad", response_class=HTMLResponse)
def export_disponibilidad(desde: str = "", hasta: str = "", u=Depends(usuario_actual)):
    """Plano de ocupación simplificado, día por día (desde y hasta incluidos):
    cuántas ocupadas hay en cada complejo y cuáles quedan libres.
    Sin fechas: hoy."""
    desde = desde or hoy_iso()
    hasta = hasta or desde
    try:
        d1, d2 = dt.date.fromisoformat(desde), dt.date.fromisoformat(hasta)
    except ValueError:
        raise HTTPException(400, "Fechas inválidas (formato YYYY-MM-DD)")
    if d2 < d1:
        raise HTTPException(400, "La fecha final no puede ser anterior a la inicial")
    if (d2 - d1).days >= disponibilidad_pdf.MAX_DIAS:
        raise HTTPException(400, f"Máximo {disponibilidad_pdf.MAX_DIAS} días por PDF")
    con = db.conectar()
    try:
        dias = disponibilidad_pdf.datos(con, desde, hasta)
    finally:
        con.close()
    return HTMLResponse(disponibilidad_pdf.html_ocupacion(desde, hasta, dias))


# ────────────────────────────────────────────────────────── adjuntos

def adjuntos_de(con, ids):
    """Archivos de una o varias reservas."""
    if not ids:
        return []
    marcas = ",".join("?" * len(ids))
    return [
        dict(a)
        for a in con.execute(
            f"SELECT * FROM adjuntos WHERE reserva_id IN ({marcas}) ORDER BY subido DESC",
            list(ids),
        )
    ]


@app.post("/api/admin/reservas/{rid}/adjuntos")
async def subir_adjunto(
    rid: int,
    archivo: UploadFile = File(...),
    categoria: str = Form("factura"),
    u=Depends(usuario_actual),
):
    con = db.conectar()
    if not con.execute("SELECT 1 FROM reservas WHERE id = ?", (rid,)).fetchone():
        con.close()
        raise HTTPException(404, "Reserva inexistente")

    extension = db.ADJUNTOS_TIPOS.get(archivo.content_type or "")
    if not extension:
        con.close()
        raise HTTPException(
            400,
            "Formato no permitido. Se aceptan PDF, JPG, PNG y WEBP.",
        )

    contenido = await archivo.read()
    if len(contenido) > db.ADJUNTOS_MAX_MB * 1024 * 1024:
        con.close()
        raise HTTPException(400, f"El archivo supera los {db.ADJUNTOS_MAX_MB} MB.")
    if not contenido:
        con.close()
        raise HTTPException(400, "El archivo está vacío.")

    os.makedirs(db.CARPETA_ADJUNTOS, exist_ok=True)
    nombre_disco = f"{rid}-{secrets.token_hex(8)}{extension}"
    with open(os.path.join(db.CARPETA_ADJUNTOS, nombre_disco), "wb") as f:
        f.write(contenido)

    original = os.path.basename(archivo.filename or f"adjunto{extension}")
    cur = con.execute(
        """INSERT INTO adjuntos (reserva_id, archivo, nombre, tipo, tamanio,
             categoria, subido_por, subido) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (rid, nombre_disco, original[:120], archivo.content_type, len(contenido),
         categoria, u["usuario"], db.ahora()),
    )
    registrar(con, u["usuario"], "adjuntar", "reserva", rid, f"{categoria}: {original[:60]}")
    con.commit()
    con.close()
    return {"ok": True, "id": cur.lastrowid}


@app.get("/api/admin/adjuntos/{aid}")
def bajar_adjunto(aid: int, u=Depends(usuario_actual)):
    con = db.conectar()
    a = con.execute("SELECT * FROM adjuntos WHERE id = ?", (aid,)).fetchone()
    con.close()
    if not a:
        raise HTTPException(404, "Archivo inexistente")
    ruta = os.path.join(db.CARPETA_ADJUNTOS, a["archivo"])
    if not os.path.exists(ruta):
        raise HTTPException(404, "El archivo ya no está en el servidor")
    return FileResponse(ruta, media_type=a["tipo"] or "application/octet-stream",
                        filename=a["nombre"])


@app.delete("/api/admin/adjuntos/{aid}")
def borrar_adjunto(aid: int, u=Depends(usuario_actual)):
    con = db.conectar()
    a = con.execute("SELECT * FROM adjuntos WHERE id = ?", (aid,)).fetchone()
    if not a:
        con.close()
        raise HTTPException(404, "Archivo inexistente")
    con.execute("DELETE FROM adjuntos WHERE id = ?", (aid,))
    registrar(con, u["usuario"], "borrar adjunto", "reserva", a["reserva_id"], a["nombre"])
    con.commit()
    con.close()
    try:
        os.remove(os.path.join(db.CARPETA_ADJUNTOS, a["archivo"]))
    except OSError:
        pass  # si el archivo ya no está, el registro igual se borró
    return {"ok": True}


# ────────────────────────────────────────────────────────── voucher

@app.get("/api/admin/voucher/{rid}", response_class=HTMLResponse)
def ver_voucher(rid: int, sin_precio: int = 0, u=Depends(usuario_actual)):
    """Voucher imprimible. Si la reserva es parte de un grupo, salen todas
    sus unidades en el mismo comprobante."""
    con = db.conectar()
    fila = con.execute(CONSULTA_RESERVAS + " WHERE r.id = ?", (rid,)).fetchone()
    if not fila:
        con.close()
        raise HTTPException(404, "Reserva inexistente")
    r = fila_reserva(con, fila)

    if r.get("grupo_id"):
        filas = con.execute(
            CONSULTA_RESERVAS + " WHERE r.grupo_id = ? AND r.estado != 'cancelada' ORDER BY r.id",
            (r["grupo_id"],),
        ).fetchall()
        unidades = [fila_reserva(con, f) for f in filas] or [r]
    else:
        unidades = [r]

    ids = [x["id"] for x in unidades]
    marcas = ",".join("?" * len(ids))
    pagos = [
        dict(p)
        for p in con.execute(
            f"SELECT * FROM pagos WHERE reserva_id IN ({marcas}) ORDER BY fecha", ids
        )
    ]
    con.close()
    return HTMLResponse(voucher.html_voucher(r, unidades, pagos, sin_precio=bool(sin_precio)))


# ────────────────────────────────────────────────────────── usuarios (solo admin)

class UsuarioNuevo(BaseModel):
    usuario: str = Field(min_length=3, max_length=30)
    nombre: str = Field(min_length=1)
    clave: str = Field(min_length=6)
    rol: str = "operador"


class UsuarioEdicion(BaseModel):
    nombre: str = Field(min_length=1)
    rol: str = "operador"
    activo: bool = True


class ClaveNueva(BaseModel):
    clave: str = Field(min_length=6)


def validar_rol(rol):
    if rol not in ("admin", "operador"):
        raise HTTPException(400, "Rol inválido")


@app.get("/api/admin/usuarios")
def listar_usuarios(u=Depends(solo_admin)):
    con = db.conectar()
    filas = con.execute(
        "SELECT id, usuario, nombre, rol, activo, creado FROM usuarios ORDER BY nombre"
    ).fetchall()
    con.close()
    return [dict(f) for f in filas]


@app.post("/api/admin/usuarios")
def crear_usuario(datos: UsuarioNuevo, u=Depends(solo_admin)):
    validar_rol(datos.rol)
    usuario = datos.usuario.strip().lower()
    con = db.conectar()
    if con.execute("SELECT 1 FROM usuarios WHERE usuario = ?", (usuario,)).fetchone():
        con.close()
        raise HTTPException(409, f"Ya existe un usuario llamado «{usuario}»")
    cur = con.execute(
        "INSERT INTO usuarios (usuario, nombre, clave_hash, rol, creado) VALUES (?, ?, ?, ?, ?)",
        (usuario, datos.nombre.strip(), db.hash_clave(datos.clave), datos.rol, db.ahora()),
    )
    registrar(con, u["usuario"], "crear", "usuario", cur.lastrowid, f"{usuario} ({datos.rol})")
    con.commit()
    con.close()
    return {"ok": True}


@app.put("/api/admin/usuarios/{uid}")
def editar_usuario(uid: int, datos: UsuarioEdicion, u=Depends(solo_admin)):
    validar_rol(datos.rol)
    con = db.conectar()
    fila = con.execute("SELECT * FROM usuarios WHERE id = ?", (uid,)).fetchone()
    if not fila:
        con.close()
        raise HTTPException(404, "Usuario inexistente")
    # no dejar el sistema sin ningún admin activo
    if (fila["rol"] == "admin" and fila["activo"]) and (datos.rol != "admin" or not datos.activo):
        otros = con.execute(
            "SELECT count(*) FROM usuarios WHERE rol = 'admin' AND activo = 1 AND id != ?", (uid,)
        ).fetchone()[0]
        if otros == 0:
            con.close()
            raise HTTPException(400, "Tiene que quedar al menos un administrador activo")
    con.execute(
        "UPDATE usuarios SET nombre = ?, rol = ?, activo = ? WHERE id = ?",
        (datos.nombre.strip(), datos.rol, 1 if datos.activo else 0, uid),
    )
    # si se desactiva, se le cierran las sesiones abiertas
    if not datos.activo:
        con.execute("DELETE FROM sesiones WHERE usuario_id = ?", (uid,))
    registrar(con, u["usuario"], "editar", "usuario", uid,
              f"{fila['usuario']} -> {datos.rol}{'' if datos.activo else ' (inactivo)'}")
    con.commit()
    con.close()
    return {"ok": True}


@app.post("/api/admin/usuarios/{uid}/clave")
def resetear_clave(uid: int, datos: ClaveNueva, u=Depends(solo_admin)):
    con = db.conectar()
    fila = con.execute("SELECT usuario FROM usuarios WHERE id = ?", (uid,)).fetchone()
    if not fila:
        con.close()
        raise HTTPException(404, "Usuario inexistente")
    con.execute("UPDATE usuarios SET clave_hash = ? WHERE id = ?", (db.hash_clave(datos.clave), uid))
    # al cambiarle la clave se cierran sus sesiones
    con.execute("DELETE FROM sesiones WHERE usuario_id = ?", (uid,))
    registrar(con, u["usuario"], "cambiar clave", "usuario", uid, fila["usuario"])
    con.commit()
    con.close()
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8091)
