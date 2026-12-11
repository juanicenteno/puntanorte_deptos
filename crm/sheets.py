# -*- coding: utf-8 -*-
"""
Sincronización del CRM con la planilla de Google Sheets (un solo sentido:
el CRM escribe, la planilla nunca escribe en el CRM).

Cada reserva ocupa una fila en la hoja LOG_RESERVAS, identificada por el
número de reserva. Si la fila existe se actualiza; si no, se agrega.

Config en el .env de la raíz del proyecto:
    GOOGLE_SHEETS_ID=<id de la planilla>
    GOOGLE_CREDENCIALES=crm/credenciales/google-service-account.json

Uso manual:
    python sheets.py probar        # diagnostica la conexión
    python sheets.py sincronizar   # vuelca todas las reservas
    python sheets.py proteger      # que solo el CRM pueda escribir la planilla
"""

import calendar
import datetime as dt
import os
import sys
import threading

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOJA = "LOG_RESERVAS"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

# Mismo orden que los títulos de la hoja. No cambiar sin tocar la planilla.
COLUMNAS = [
    "Fecha carga", "N° reserva", "Titular", "Empresa", "Complejo", "Unidad",
    "Tipología", "Adultos", "Menores", "Check-in", "Check-out", "Noches",
    "Motivo", "Estado", "Tarifa total", "Pagado", "Saldo", "Facturación",
    "Origen", "Observaciones",
]

ETIQUETA_ESTADO = {
    "sin_sena": "Sin seña (pendiente de pago)",
    "con_sena": "Con seña",
    "cancelada": "CANCELADA",
}
ETIQUETA_TIPO = {
    "bloqueo": "Bloqueada",
    "interna": "Ocupación interna",
    "mantenimiento": "Mantenimiento",
}


# ─── configuración ──────────────────────────────────────────────────

def _leer_env():
    """Lee el .env de la raíz (KEY=VALOR), sin dependencias."""
    valores = {}
    ruta = os.path.join(RAIZ, ".env")
    if os.path.exists(ruta):
        for linea in open(ruta, encoding="utf-8"):
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            k, v = linea.split("=", 1)
            valores[k.strip()] = v.strip().strip('"').strip("'")
    valores.update(os.environ)
    return valores


def config():
    env = _leer_env()
    cred = env.get("GOOGLE_CREDENCIALES", "crm/credenciales/google-service-account.json")
    if not os.path.isabs(cred):
        cred = os.path.join(RAIZ, cred)
    return {"sheet_id": env.get("GOOGLE_SHEETS_ID", "").strip(), "credenciales": cred}


def configurado():
    c = config()
    return bool(c["sheet_id"]) and os.path.exists(c["credenciales"])


def _libro():
    """Abre la planilla con la cuenta de servicio."""
    import gspread
    from google.oauth2.service_account import Credentials

    c = config()
    if not c["sheet_id"]:
        raise RuntimeError("Falta GOOGLE_SHEETS_ID en el .env")
    if not os.path.exists(c["credenciales"]):
        raise RuntimeError(f"No encuentro las credenciales en {c['credenciales']}")

    cred = Credentials.from_service_account_file(c["credenciales"], scopes=SCOPES)
    return gspread.authorize(cred).open_by_key(c["sheet_id"])


def _hoja(libro=None):
    """Devuelve la worksheet LOG_RESERVAS lista para escribir."""
    libro = libro or _libro()
    try:
        return libro.worksheet(HOJA)
    except Exception:
        # si la hoja no existe, se crea con los títulos
        ws = libro.add_worksheet(title=HOJA, rows=1000, cols=len(COLUMNAS))
        ws.update(values=[COLUMNAS], range_name=f"A1:{chr(64 + len(COLUMNAS))}1")
        return ws


# ─── armado de la fila ──────────────────────────────────────────────

def _f(iso):
    """2027-01-10T12:00:00 -> 10/01/2027"""
    if not iso:
        return ""
    s = str(iso)[:10]
    try:
        a, m, d = s.split("-")
        return f"{d}/{m}/{a}"
    except ValueError:
        return s


def fila(r):
    """dict de reserva (como lo devuelve la API) -> lista de celdas."""
    ocupacion = r.get("tipo") in ETIQUETA_TIPO  # bloqueo / interna / mantenimiento
    titular = (r.get("notas") or ETIQUETA_TIPO[r["tipo"]]) if ocupacion else r.get("huesped", "")

    # una cancelación manda sobre el tipo: si no, operación sigue viendo
    # en la planilla un bloqueo que ya se levantó
    if r.get("estado") == "cancelada":
        estado = ETIQUETA_ESTADO["cancelada"]
    elif ocupacion:
        estado = ETIQUETA_TIPO[r["tipo"]]
    else:
        estado = ETIQUETA_ESTADO.get(r.get("estado", ""), r.get("estado", ""))

    noches = ""
    try:
        d1 = dt.date.fromisoformat(r["llegada"])
        d2 = dt.date.fromisoformat(r["salida"])
        noches = (d2 - d1).days
    except Exception:
        pass

    facturacion = {
        "pendiente": "Pendiente",
        "facturada": f"Facturada {r.get('nro_factura', '')}".strip(),
        "no_aplica": "No aplica",
    }.get(r.get("facturacion", ""), "")

    return [
        _f(r.get("creado")), r.get("id", ""), titular, r.get("empresa") or "",
        r.get("complejo", ""), r.get("depto", ""), r.get("tipologia", ""),
        # un bloqueo no tiene huéspedes ni tarifa: se dejan en blanco
        "" if ocupacion else r.get("adultos", ""),
        "" if ocupacion else r.get("menores", ""),
        _f(r.get("llegada")), _f(r.get("salida")), noches,
        r.get("motivo", ""), estado,
        # estadía + consumos: así "Tarifa total" - "Pagado" da el saldo
        "" if ocupacion else r.get("total", r.get("tarifa_total", 0)),
        "" if ocupacion else r.get("pagado", 0),
        "" if ocupacion else r.get("saldo", 0),
        facturacion, r.get("origen", ""), r.get("notas", ""),
    ]


# ─── escritura ──────────────────────────────────────────────────────

def _rango(n_fila):
    ultima = chr(64 + len(COLUMNAS))  # 20 columnas -> T
    return f"A{n_fila}:{ultima}{n_fila}"


def volcar(reservas):
    """Agrega o actualiza las reservas dadas. Devuelve (agregadas, actualizadas)."""
    ws = _hoja()
    # mapa  numero de reserva -> fila, leyendo la columna B de una sola vez
    existentes = {}
    for i, valor in enumerate(ws.col_values(2), start=1):
        if i == 1:
            continue
        if str(valor).strip():
            existentes[str(valor).strip()] = i

    nuevas, cambios = [], []
    for r in reservas:
        datos = fila(r)
        n = existentes.get(str(r.get("id")))
        if n:
            cambios.append({"range": _rango(n), "values": [datos]})
        else:
            nuevas.append(datos)
    # todas las filas existentes en un solo pedido: de a una, una
    # sincronización completa se comía la cuota de escrituras de Google
    if cambios:
        ws.batch_update(cambios)
    actualizadas = len(cambios)
    if nuevas:
        ws.append_rows(nuevas, value_input_option="USER_ENTERED")
    return len(nuevas), actualizadas


# ─── grilla mensual (lo que mira operación todos los días) ──────────

MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO",
         "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]

COLOR_ESTADO = {
    "con_sena": "3F9960",
    "sin_sena": "E8A13C",
}
COLOR_TIPO = {
    "bloqueo": "8A8A8A",
    "interna": "6B5A8A",
    "mantenimiento": "8A6F4D",
}
BLANCO = "FFFFFF"
FINDE = "EFE9DC"
PRIMERA_FILA = 4  # las filas 1-3 son el título y los encabezados de día


def _rgb(hexa):
    return {
        "red": int(hexa[0:2], 16) / 255,
        "green": int(hexa[2:4], 16) / 255,
        "blue": int(hexa[4:6], 16) / 255,
    }


def _col(n):
    """1 -> A, 27 -> AA"""
    letras = ""
    while n:
        n, resto = divmod(n - 1, 26)
        letras = chr(65 + resto) + letras
    return letras


def _mapa_filas(ws, complejos):
    """{(complejo, unidad): número de fila} leyendo la columna A de la hoja."""
    mapa, complejo = {}, None
    for i, valor in enumerate(ws.col_values(1), start=1):
        texto = (valor or "").strip()
        if not texto:
            continue
        primera = texto.split("\n")[0].strip()
        if primera.upper() == RESUMEN:
            break  # lo que sigue son los totales del día, no unidades
        if primera.upper() in complejos:
            complejo = primera.upper()
            continue
        if complejo:
            unidad = primera.split("  (")[0].strip()
            mapa[(complejo, unidad)] = i
    return mapa


def _reservas_entre(desde, hasta):
    """Reservas vivas que pisan el rango (fechas ISO)."""
    import app
    import db

    con = db.conectar()
    filas = con.execute(
        app.CONSULTA_RESERVAS
        + " WHERE r.estado != 'cancelada' AND r.llegada < ? AND r.salida > ?",
        (hasta, desde),
    ).fetchall()
    datos = [app.fila_reserva(con, f) for f in filas]
    con.close()
    return datos


DIAS_SEM = ["LU", "MA", "MI", "JU", "VI", "SA", "DO"]
NAVY = "14242E"
GOLD = "B08D57"
GOLD_LT = "C9A96E"
CREAM = "F5F2EC"
INTERNO = "D9D2C5"


def etiqueta_unidad(unidad, tipologia="", camas="", capacidad=0, vendible=1):
    """Texto de la columna A: nombre, tipología con capacidad y camas.

        Mono 01
        Monoambiente · 3 pax
        🛏 3 individuales

    La primera línea tiene que ser solo el nombre: es lo que lee
    _mapa_filas para ubicar cada reserva en su fila."""
    lineas = [unidad + ("" if vendible else "  (USO INTERNO)")]
    detalle = " · ".join(x for x in [tipologia, f"{capacidad} pax" if capacidad else ""] if x)
    if detalle:
        lineas.append(detalle)
    if camas:
        lineas.append(f"🛏 {camas}")
    return "\n".join(lineas)


# ─── resumen del día (al pie de cada mes) ───────────────────────────
# Mismo criterio que la planilla operativa que usaban antes:
#   A  monoambientes
#   B  2 dormitorios de El Descanso y 1 dormitorio de Carmela (mismo rango)
#   C  2 dormitorios de Carmela (premium)
#   D  India, en Las Grutas (otra localidad: no se suma a A)
RESUMEN = "RESUMEN DEL DÍA"
FILAS_RESUMEN = [
    ("ocupadas", "Ocupadas"),
    ("refaccion", "En refacción / mantenimiento"),
    ("libres", "Libres (total)"),
    ("A", "A · Monoambientes libres"),
    ("B", "B · 2 dorm. Descanso / 1 dorm. Carmela libres"),
    ("C", "C · 2 dorm. Carmela (premium) libres"),
    ("D", "D · India (Las Grutas) libres"),
]


def grupo_unidad(complejo, tipologia):
    # India está en Las Grutas: va aparte para no mezclarlo con Playas Doradas
    if complejo.upper() == "INDIA":
        return "D"
    t = (tipologia or "").lower()
    if t.startswith("monoambiente"):
        return "A"
    if complejo.upper() == "CARMELA" and t.startswith("2 dorm"):
        return "C"
    if t.startswith(("1 dorm", "2 dorm")):
        return "B"
    return None


def _inventario():
    """Unidades de los complejos publicados, en el orden de la planilla."""
    import db

    con = db.conectar()
    filas = con.execute(
        """SELECT c.nombre AS complejo, d.nombre AS unidad, d.tipologia,
                  d.camas, d.capacidad, d.vendible
           FROM departamentos d JOIN complejos c ON c.id = d.complejo_id
           WHERE c.publicado = 1 AND d.activo = 1
           ORDER BY c.id, d.id"""
    ).fetchall()
    con.close()
    return [dict(f) for f in filas]


def _indice_del_mes(libro, anio, mes):
    """Dónde insertar la pestaña para que los meses queden en orden."""
    idx = len(libro.worksheets())
    for i, ws in enumerate(libro.worksheets()):
        partes = ws.title.rsplit(" ", 1)
        if len(partes) == 2 and partes[0] in MESES and partes[1].isdigit():
            if (int(partes[1]), MESES.index(partes[0]) + 1) > (anio, mes):
                return i
    return idx


def crear_hoja_mes(libro, anio, mes):
    """Crea la pestaña de un mes que todavía no existe, con la misma forma
    que las que genera generar_planilla.py."""
    nombre = f"{MESES[mes - 1]} {anio}"
    dias = calendar.monthrange(anio, mes)[1]
    inventario = _inventario()
    if not inventario:
        return None

    valores = [
        [nombre] + [""] * dias,
        ["Unidad"] + [str(d) for d in range(1, dias + 1)],
        [""] + [DIAS_SEM[dt.date(anio, mes, d).weekday()] for d in range(1, dias + 1)],
    ]
    filas_complejo, filas_internas = [], []
    complejo_actual = None
    n = 4
    for u in inventario:
        if u["complejo"] != complejo_actual:
            complejo_actual = u["complejo"]
            valores.append([complejo_actual.upper()] + [""] * dias)
            filas_complejo.append(n)
            n += 1
        etiqueta = etiqueta_unidad(u["unidad"], u["tipologia"], u["camas"],
                                   u["capacidad"], u["vendible"])
        valores.append([etiqueta] + [""] * dias)
        if not u["vendible"]:
            filas_internas.append(n)
        n += 1
    ultima = n - 1

    ws = libro.add_worksheet(
        title=nombre, rows=ultima + len(FILAS_RESUMEN) + 4, cols=dias + 2,
        index=_indice_del_mes(libro, anio, mes),
    )
    ws.update(values=valores, range_name=f"A1:{_col(dias + 1)}{ultima}")

    letra = _col(dias + 1)
    formatos = [
        {"range": f"A1:{letra}1",
         "format": {"textFormat": {"bold": True, "fontSize": 13,
                                   "foregroundColor": _rgb(NAVY)}}},
        {"range": f"A2:{letra}3",
         "format": {"backgroundColor": _rgb(NAVY),
                    "horizontalAlignment": "CENTER",
                    "textFormat": {"bold": True, "fontSize": 9,
                                   "foregroundColor": _rgb("FFFFFF")}}},
        {"range": f"A{PRIMERA_FILA}:A{ultima}",
         "format": {"backgroundColor": _rgb(CREAM), "wrapStrategy": "WRAP",
                    "verticalAlignment": "MIDDLE",
                    "textFormat": {"bold": True, "fontSize": 9,
                                   "foregroundColor": _rgb(NAVY)}}},
    ]
    # fines de semana en los encabezados
    for d in range(1, dias + 1):
        if dt.date(anio, mes, d).weekday() >= 5:
            c = _col(d + 1)
            formatos.append({"range": f"{c}2:{c}3",
                             "format": {"backgroundColor": _rgb(GOLD)}})
    for f in filas_complejo:
        formatos.append({"range": f"A{f}:{letra}{f}",
                         "format": {"backgroundColor": _rgb(NAVY),
                                    "textFormat": {"bold": True, "fontSize": 9,
                                                   "foregroundColor": _rgb(GOLD_LT)}}})
    for f in filas_internas:
        formatos.append({"range": f"A{f}:{letra}{f}",
                         "format": {"backgroundColor": _rgb(INTERNO)}})
    ws.batch_format(formatos)
    # ojo: no se combinan las celdas de la fila de complejo. Google no deja
    # congelar la columna A si una celda combinada la cruza, y el panel
    # congelado vale más que el merge (el color ya hace de banda).
    try:
        ws.freeze(rows=3, cols=1)
    except Exception as e:
        print(f"[sheets] no se pudo congelar el panel de {nombre}: {str(e)[:120]}")
    try:
        proteger(libro, [ws])
    except Exception as e:
        print(f"[sheets] no se pudo proteger {nombre}: {str(e)[:120]}")
    print(f"[sheets] pestaña creada: {nombre}")
    return ws


# ─── protección: la planilla es solo lectura, escribe únicamente el CRM ──

DESCRIPCION_PROTECCION = "Solo la escribe el CRM: los cambios se hacen en /admin"


def _mail_cuenta_servicio():
    import json
    with open(config()["credenciales"], encoding="utf-8") as f:
        return json.load(f)["client_email"]


def proteger(libro=None, hojas=None):
    """Protege las pestañas para que solo la cuenta del CRM pueda editarlas.
    Las personas las siguen viendo, pero Google no les deja escribir.
    (El dueño de la planilla siempre puede editar: Google no permite quitárselo.)
    Idempotente: las que ya tienen esta protección no se tocan.
    Devuelve cuántas pestañas protegió."""
    libro = libro or _libro()
    hojas = hojas if hojas is not None else libro.worksheets()
    datos = libro.fetch_sheet_metadata(
        params={"fields": "sheets(properties.sheetId,protectedRanges(description,range))"})
    ya = set()
    for h in datos.get("sheets", []):
        for p in h.get("protectedRanges", []):
            rango = p.get("range", {})
            # protección de la hoja entera = el rango solo trae el sheetId
            if p.get("description") == DESCRIPCION_PROTECCION and set(rango) <= {"sheetId"}:
                ya.add(rango.get("sheetId", 0))
    mail = _mail_cuenta_servicio()
    pedidos = [{
        "addProtectedRange": {"protectedRange": {
            "range": {"sheetId": ws.id},
            "description": DESCRIPCION_PROTECCION,
            "warningOnly": False,
            "editors": {"users": [mail]},
        }}} for ws in hojas if ws.id not in ya]
    if pedidos:
        libro.batch_update({"requests": pedidos})
    return len(pedidos)


def _agregar_unidades_faltantes(ws, mapa, inventario, dias):
    """Si en el CRM hay unidades que la pestaña no tiene (un complejo nuevo,
    como India), las inserta al final de las unidades, antes del resumen,
    cada grupo con su fila de complejo. Devuelve True si agregó algo."""
    faltan = [u for u in inventario if (u["complejo"].upper(), u["unidad"]) not in mapa]
    if not faltan:
        return False
    filas, cabeceras = [], []
    actual = None
    for u in faltan:
        if u["complejo"] != actual:
            actual = u["complejo"]
            cabeceras.append(len(filas))
            filas.append([actual.upper()] + [""] * dias)
        filas.append([etiqueta_unidad(u["unidad"], u["tipologia"], u["camas"],
                                      u["capacidad"], u["vendible"])] + [""] * dias)
    desde = max(mapa.values()) + 1
    # se insertan filas nuevas: lo de abajo (separador y resumen) baja solo
    ws.insert_rows(filas, row=desde, value_input_option="RAW")
    letra = _col(dias + 1)
    formatos = [{
        "range": f"A{desde}:A{desde + len(filas) - 1}",
        "format": {"backgroundColor": _rgb(CREAM), "wrapStrategy": "WRAP",
                   "verticalAlignment": "MIDDLE",
                   "textFormat": {"bold": True, "fontSize": 9, "foregroundColor": _rgb(NAVY)}},
    }]
    for i in cabeceras:
        formatos.append({
            "range": f"A{desde + i}:{letra}{desde + i}",
            "format": {"backgroundColor": _rgb(NAVY),
                       "textFormat": {"bold": True, "fontSize": 9, "foregroundColor": _rgb(GOLD_LT)}},
        })
    ws.batch_format(formatos)
    print(f"[sheets] {ws.title}: agregadas {len(faltan)} unidades nuevas")
    return True


def pintar_mes(libro, anio, mes, crear=True):
    """Reescribe la grilla del mes desde la base. Idempotente: lo que ya no
    está en el CRM desaparece de la planilla. Si la pestaña no existe la
    crea, para que una reserva nunca quede sin reflejar."""
    nombre = f"{MESES[mes - 1]} {anio}"
    try:
        ws = libro.worksheet(nombre)
    except Exception:
        if not crear:
            return False
        ws = crear_hoja_mes(libro, anio, mes)
        if ws is None:
            return False

    dias = calendar.monthrange(anio, mes)[1]
    primero = dt.date(anio, mes, 1)
    siguiente = dt.date(anio + (mes == 12), (mes % 12) + 1, 1)

    reservas = _reservas_entre(primero.isoformat(), siguiente.isoformat())
    inventario_lista = _inventario()
    complejos = {r["complejo"].upper() for r in reservas}
    complejos |= {u["complejo"].upper() for u in inventario_lista}
    mapa = _mapa_filas(ws, complejos)
    if not mapa:
        return False
    if _agregar_unidades_faltantes(ws, mapa, inventario_lista, dias):
        mapa = _mapa_filas(ws, complejos)
    ultima = max(mapa.values())

    # 1) matriz de textos, toda en blanco y después se completa
    alto = ultima - PRIMERA_FILA + 1
    matriz = [["" for _ in range(dias)] for _ in range(alto)]
    # qué hay cada noche en cada fila: "ocupada" o "refaccion" (para el resumen)
    noche = [[None] * dias for _ in range(alto)]
    formatos = []

    for r in reservas:
        fila_n = mapa.get((r["complejo"].upper(), r["depto"]))
        if not fila_n:
            continue
        llegada = dt.date.fromisoformat(r["llegada"])
        salida = dt.date.fromisoformat(r["salida"])
        # se ocupan las noches: desde la llegada hasta el día antes de la salida
        d1 = max(llegada, primero)
        d2 = min(salida - dt.timedelta(days=1), dt.date(anio, mes, dias))
        if d2 < d1:
            continue
        color = COLOR_TIPO.get(r["tipo"]) or COLOR_ESTADO.get(r["estado"], "8A8A8A")
        texto = r["huesped"] or r.get("notas") or ETIQUETA_TIPO.get(r["tipo"], "")
        if r.get("empresa"):
            texto = f"{texto} ({r['empresa']})"
        for d in range(d1.day, d2.day + 1):
            matriz[fila_n - PRIMERA_FILA][d - 1] = texto
            noche[fila_n - PRIMERA_FILA][d - 1] = (
                "refaccion" if r["tipo"] == "mantenimiento" else "ocupada")
        formatos.append({
            "range": f"{_col(d1.day + 1)}{fila_n}:{_col(d2.day + 1)}{fila_n}",
            "format": {
                "backgroundColor": _rgb(color),
                "textFormat": {"foregroundColor": _rgb(BLANCO), "bold": True, "fontSize": 8},
            },
        })

    # 2) reset del formato: fondo blanco, y los findes sombreados
    reset = []
    for d in range(1, dias + 1):
        letra = _col(d + 1)
        finde = dt.date(anio, mes, d).weekday() >= 5
        reset.append({
            "range": f"{letra}{PRIMERA_FILA}:{letra}{ultima}",
            "format": {
                "backgroundColor": _rgb(FINDE if finde else BLANCO),
                "textFormat": {"foregroundColor": _rgb("14242E"), "bold": False, "fontSize": 9},
            },
        })

    # 3) columna A: tipología, capacidad y camas al día con el CRM
    inventario = {(u["complejo"].upper(), u["unidad"]): u for u in _inventario()}
    col_a = ws.col_values(1)[PRIMERA_FILA - 1:ultima]
    col_a += [""] * (alto - len(col_a))
    for (complejo, unidad), fila_n in mapa.items():
        u = inventario.get((complejo, unidad))
        if u:
            col_a[fila_n - PRIMERA_FILA] = etiqueta_unidad(
                u["unidad"], u["tipologia"], u["camas"], u["capacidad"], u["vendible"])

    # 4) resumen del día al pie
    cuentas = {k: [0] * dias for k, _ in FILAS_RESUMEN}
    for (complejo, unidad), fila_n in mapa.items():
        u = inventario.get((complejo, unidad), {})
        grupo = grupo_unidad(complejo, u.get("tipologia")) if u.get("vendible", 1) else None
        for d in range(dias):
            estado = noche[fila_n - PRIMERA_FILA][d]
            if estado == "ocupada":
                cuentas["ocupadas"][d] += 1
            elif estado == "refaccion":
                cuentas["refaccion"][d] += 1
            else:
                cuentas["libres"][d] += 1
                if grupo:
                    cuentas[grupo][d] += 1
    inicio = ultima + 2  # una fila en blanco de separación
    fin = inicio + len(FILAS_RESUMEN)
    if ws.row_count < fin:
        ws.add_rows(fin - ws.row_count)
    resumen = [[""] * (dias + 1), [RESUMEN] + [""] * dias]
    resumen += [[etiqueta] + cuentas[k] for k, etiqueta in FILAS_RESUMEN]

    letra = _col(dias + 1)
    ws.batch_update([
        {"range": f"A{PRIMERA_FILA}:{letra}{ultima}",
         "values": [[col_a[i]] + matriz[i] for i in range(alto)]},
        {"range": f"A{ultima + 1}:{letra}{fin}", "values": resumen},
    ])

    resumen_fmt = [
        {"range": f"A{inicio}:{letra}{inicio}",
         "format": {"backgroundColor": _rgb(NAVY),
                    "textFormat": {"bold": True, "fontSize": 9,
                                   "foregroundColor": _rgb(GOLD_LT)}}},
        {"range": f"A{inicio + 1}:A{fin}",
         "format": {"backgroundColor": _rgb(CREAM), "wrapStrategy": "WRAP",
                    "textFormat": {"bold": True, "fontSize": 9,
                                   "foregroundColor": _rgb(NAVY)}}},
        {"range": f"B{inicio + 1}:{letra}{fin}",
         "format": {"backgroundColor": _rgb(BLANCO), "horizontalAlignment": "CENTER",
                    "textFormat": {"bold": False, "fontSize": 9,
                                   "foregroundColor": _rgb(NAVY)}}},
        # las de disponibilidad, en negrita: son las que se miran para cotizar
        {"range": f"B{inicio + 3}:{letra}{fin}",
         "format": {"textFormat": {"bold": True, "fontSize": 9,
                                   "foregroundColor": _rgb(NAVY)}}},
    ]
    ws.batch_format(reset + formatos + resumen_fmt)

    # 5) alto de fila para que entren las tres líneas de la etiqueta
    pedidos = [{
        "updateDimensionProperties": {
            "range": {"sheetId": ws.id, "dimension": "COLUMNS",
                      "startIndex": 0, "endIndex": 1},
            "properties": {"pixelSize": 230}, "fields": "pixelSize"}}]
    for fila_n in mapa.values():
        pedidos.append({
            "updateDimensionProperties": {
                "range": {"sheetId": ws.id, "dimension": "ROWS",
                          "startIndex": fila_n - 1, "endIndex": fila_n},
                "properties": {"pixelSize": 50}, "fields": "pixelSize"}})
    libro.batch_update({"requests": pedidos})
    return True


def _meses_entre(d1, d2):
    """{(año, mes)} de todos los meses entre dos fechas, ambas incluidas."""
    meses, anio, mes = set(), d1.year, d1.month
    while (anio, mes) <= (d2.year, d2.month):
        meses.add((anio, mes))
        anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)
    return meses


def pintar_meses(fechas):
    """Repinta los meses tocados por las fechas dadas (lista de ISO)."""
    dias = []
    for f in fechas:
        if not f:
            continue
        try:
            dias.append(dt.date.fromisoformat(str(f)[:10]))
        except ValueError:
            continue
    if not dias:
        return
    meses = _meses_entre(min(dias), max(dias))
    libro = _libro()
    for anio, mes in sorted(meses):
        pintar_mes(libro, anio, mes)


def sincronizar_en_segundo_plano(reservas, fechas_extra=()):
    """Escribe el log y repinta la grilla de los meses tocados, sin bloquear
    la respuesta HTTP ni romper el CRM si Google falla.

    `fechas_extra` sirve cuando una reserva se movió de fecha: hay que
    repintar también el mes del que se fue."""
    if not configurado():
        return

    fechas = list(fechas_extra)
    for r in reservas:
        fechas += [r.get("llegada"), r.get("salida")]

    def tarea():
        try:
            volcar(reservas)
        except Exception as e:
            print(f"[sheets] no se pudo escribir el log: {type(e).__name__}: {str(e)[:200]}")
        try:
            pintar_meses(fechas)
        except Exception as e:
            print(f"[sheets] no se pudo pintar la grilla: {type(e).__name__}: {str(e)[:200]}")

    threading.Thread(target=tarea, daemon=True).start()


# ─── CLI ────────────────────────────────────────────────────────────

def _todas_las_reservas():
    import app
    import db

    con = db.conectar()
    filas = con.execute(app.CONSULTA_RESERVAS + " ORDER BY r.id").fetchall()
    datos = []
    for f in filas:
        r = app.fila_reserva(con, f)
        d = con.execute(
            "SELECT tipologia FROM departamentos WHERE id = ?", (r["depto_id"],)
        ).fetchone()
        r["tipologia"] = d["tipologia"] if d else ""
        datos.append(r)
    con.close()
    return datos


def _con_reintento(tarea, intentos=3):
    """Si Google responde 429 (cuota por minuto), espera y reintenta."""
    import time
    for n in range(intentos):
        try:
            return tarea()
        except Exception as e:
            if "429" not in str(e) or n == intentos - 1:
                raise
            print("  Google pidió esperar (cuota por minuto): reintento en 65 s...")
            time.sleep(65)


def _explicar_error(e):
    """Traduce los errores típicos de Google a algo accionable."""
    msg = str(e)
    print(f"\nERROR: {type(e).__name__}")
    print(" ", msg[:300])
    if "must not be an Office file" in msg:
        print("\n  >>> La planilla está subida como archivo de Excel.")
        print("      Abrila en Drive y hacé: Archivo > Guardar como Hoja de cálculo de Google.")
        print("      Eso crea una copia con ID nuevo: compartila con la cuenta de")
        print("      servicio como Editor y poné ese ID nuevo en GOOGLE_SHEETS_ID.")
    elif "PERMISSION_DENIED" in msg or "404" in msg or "not found" in msg.lower():
        print("\n  >>> Revisá que la planilla esté compartida como Editor con:")
        try:
            import json
            print("     ", json.load(open(config()["credenciales"], encoding="utf-8"))["client_email"])
        except Exception:
            pass
    elif "has not been used in project" in msg or "disabled" in msg:
        print("\n  >>> Falta habilitar la API en Google Cloud (APIs y servicios > Biblioteca).")


def probar():
    c = config()
    print("Planilla:", c["sheet_id"] or "(falta GOOGLE_SHEETS_ID en el .env)")
    print("Credenciales:", c["credenciales"],
          "(existe)" if os.path.exists(c["credenciales"]) else "(NO EXISTE)")
    if not configurado():
        print("\nFalta configuración. Completá el .env y volvé a probar.")
        return 1
    try:
        ws = _hoja()
    except Exception as e:
        _explicar_error(e)
        return 1
    print("\nConexion OK. Hoja:", ws.title, f"({ws.row_count} filas)")
    print("Titulos:", ws.row_values(1)[:6], "...")
    return 0


def main():
    accion = sys.argv[1] if len(sys.argv) > 1 else "probar"
    if accion == "probar":
        sys.exit(probar())
    if accion == "proteger":
        if not configurado():
            print("Falta configuración en el .env. Corré: python sheets.py probar")
            sys.exit(1)
        try:
            n = proteger()
        except Exception as e:
            _explicar_error(e)
            sys.exit(1)
        print(f"Protegidas {n} pestañas nuevas. Solo el CRM ({_mail_cuenta_servicio()}) "
              "y el dueño de la planilla pueden escribir.")
        sys.exit(0)
    if accion == "sincronizar":
        if not configurado():
            print("Falta configuración en el .env. Corré: python sheets.py probar")
            sys.exit(1)
        reservas = _todas_las_reservas()
        try:
            nuevas, act = volcar(reservas)
        except Exception as e:
            _explicar_error(e)
            sys.exit(1)
        print(f"Log: {len(reservas)} reservas ({nuevas} nuevas, {act} actualizadas).")
        # la sincronización completa deja la hoja igual a la base: saca las
        # filas de reservas que ya no existen
        try:
            vivas = {str(r["id"]) for r in reservas}
            ws = _hoja()
            sobran = [
                i for i, v in enumerate(ws.col_values(2), start=1)
                if i > 1 and str(v).strip() and str(v).strip() not in vivas
            ]
            for i in reversed(sobran):  # de abajo hacia arriba, si no se corren
                ws.delete_rows(i)
            if sobran:
                print(f"Log: {len(sobran)} filas viejas eliminadas.")
        except Exception as e:
            print(f"[sheets] no se pudieron limpiar las filas viejas: {str(e)[:150]}")
        # repinta las grillas: las pestañas que ya existen y, además, los
        # meses donde hay reservas aunque todavía no tengan pestaña
        try:
            libro = _libro()
            meses = set()
            for ws in libro.worksheets():
                partes = ws.title.rsplit(" ", 1)
                if len(partes) == 2 and partes[0] in MESES and partes[1].isdigit():
                    meses.add((int(partes[1]), MESES.index(partes[0]) + 1))
            for r in reservas:
                if r.get("estado") == "cancelada":
                    continue
                try:
                    d1 = dt.date.fromisoformat(r["llegada"])
                    d2 = dt.date.fromisoformat(r["salida"]) - dt.timedelta(days=1)
                except Exception:
                    continue
                meses |= _meses_entre(d1, d2)
            # cada mes son 3-4 escrituras y Google corta en ~60 por minuto:
            # con la pausa una planilla de un año entero entra sin errores
            import time
            pintados = 0
            for i, (a, m) in enumerate(sorted(meses)):
                if i:
                    time.sleep(6)
                if _con_reintento(lambda: pintar_mes(libro, a, m)):
                    pintados += 1
                    print(f"  {MESES[m - 1]} {a} listo")
            print(f"Grilla: {pintados} meses repintados.")
            # de paso, que ninguna pestaña quede editable a mano
            n = _con_reintento(lambda: proteger(libro))
            if n:
                print(f"Protección: {n} pestañas protegidas (solo escribe el CRM).")
        except Exception as e:
            _explicar_error(e)
            sys.exit(1)
        sys.exit(0)
    print(__doc__)
    sys.exit(1)


if __name__ == "__main__":
    main()
