# -*- coding: utf-8 -*-
"""
Importa al CRM las ocupaciones de la planilla operativa de Excel
(una hoja por mes, una fila por unidad, un casillero por noche).

Uso (desde la carpeta crm/):

    python importar_planilla.py planilla.xlsx                  # solo muestra el plan
    python importar_planilla.py planilla.xlsx --aplicar        # lo carga, sin montos

Qué hace:
  · Lee cada hoja de mes (NOVIEMBRE, DICIEMBRE, ...). El año sale de la
    misma hoja ("NOVIEMBRE 2026" o una fecha en el encabezado).
  · Junta los casilleros seguidos de una unidad con el mismo texto en una
    sola estadía, aunque cruce de un mes al otro.
  · Interpreta el texto: PERSONAL / ALBAÑILES / GABRIELA son ocupación
    interna, REFACCION es mantenimiento y el resto son reservas de empresa
    o de un huésped (ver REGLAS más abajo).
  · No pisa nada: si la unidad ya tiene otra reserva en esas fechas, esa
    estadía se saltea y se lista como conflicto para resolver a mano.
  · Se puede correr dos veces: lo que ya importó (mismas fechas y unidad,
    cargado por "importacion") no se duplica.
  · Con --aplicar, al final manda a la planilla de Google solo las
    reservas nuevas y repinta los meses tocados. No borra nada del Sheets.

Sin --aplicar no escribe nada: es la forma de revisar antes.
"""
import argparse
import calendar
import datetime as dt
import os
import re
import sys
import unicodedata

import openpyxl

import db

USUARIO = "importacion"

MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO",
         "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]

# Empresas que aparecen solas en la planilla (el casillero dice solo el nombre)
EMPRESAS = {
    "TR": "TR",
    "TERBAY": "Terbay",
    "SPI": "SPI",
    "VMOS": "VMOS",
    "EDERSA": "EDERSA",
    "ALT3": "ALT3",
    "UOCRA": "UOCRA",
    "YPF": "YPF",
    "GEOSERVICE": "Geoservice",
}


def sin_acentos(texto):
    t = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in t if not unicodedata.combining(c))


def clave(texto):
    """Forma comparable de un texto: mayúsculas, sin acentos, espacios simples."""
    return re.sub(r"\s+", " ", sin_acentos(str(texto)).upper()).strip()


def ocupacion(tipo, nota):
    return {"tipo": tipo, "notas": nota, "huesped": "", "empresa": None,
            "adultos": 1, "requerimientos": ""}


def reserva(huesped, empresa=None, adultos=1, requerimientos="", notas=""):
    return {"tipo": "reserva", "huesped": huesped, "empresa": empresa,
            "adultos": adultos, "requerimientos": requerimientos, "notas": notas}


# Reglas en orden: la primera que coincide con el texto del casillero gana.
# Cada una devuelve los datos de la reserva. Lo que se agregue acá queda
# disponible para las próximas importaciones.
REGLAS = [
    (r"^PERSONAL$", lambda m, t: ocupacion("interna", "Personal")),
    (r"^ALBANILES$", lambda m, t: ocupacion("interna", "Albañiles")),
    (r"^GABRIELA$", lambda m, t: ocupacion("interna", "Gabriela")),
    (r"^REFACCION$", lambda m, t: ocupacion("mantenimiento", "Refacción")),
    # "VMOS GERARDO PEÑA" -> empresa VMOS, huésped Gerardo Peña
    # (el nombre se toma del texto original para no perder la ñ ni los acentos)
    (r"^VMOS (.+)$", lambda m, t: reserva(t.strip().split(None, 1)[1].title(), "VMOS")),
    # "GEOSERVICE AGREGAR COMIDA" -> el resto es un pedido, no un nombre
    (r"^GEOSERVICE AGREGAR COMIDA$",
     lambda m, t: reserva("Personal de Geoservice", "Geoservice", requerimientos="Agregar comida")),
    # "1 Sciamanna" / "SCIAMANNA": el número adelante es la cantidad de personas
    (r"^(?:(\d+) )?SCIAMANNA$",
     lambda m, t: reserva("Sciamanna", adultos=int(m.group(1) or 1))),
    # la planilla lo escribe de las dos formas; se unifica para que sea una estadía
    (r"^ADEL[IY]S ZEA$", lambda m, t: reserva("Adelys Zea")),
    (r"^MARTIN CANELA / VMOS / SOLICITADO X GABRIELA \. MARINA ALVAREZ TOLEDO / VMOS / PEDIDO POR GABRIELA$",
     lambda m, t: reserva("Martín Canela y Marina Álvarez Toledo", "VMOS", adultos=2,
                       notas="Pedido por Gabriela")),
]


def interpretar(texto):
    k = clave(texto)
    if k in EMPRESAS:
        nombre = EMPRESAS[k]
        return reserva(f"Personal de {nombre}", nombre), True
    for patron, armar in REGLAS:
        m = re.match(patron, k)
        if m:
            return armar(m, str(texto)), True
    # texto desconocido: se carga como reserva a nombre de lo que dice,
    # y se avisa para que alguien lo revise
    return reserva(str(texto).strip()), False


# ─── lectura de la planilla ─────────────────────────────────────────

def anio_de_la_hoja(ws):
    for fila in ws.iter_rows(min_row=1, max_row=3):
        for c in fila:
            if isinstance(c.value, (dt.date, dt.datetime)):
                return c.value.year
            if isinstance(c.value, str):
                m = re.search(r"\b(20\d\d)\b", c.value)
                if m:
                    return int(m.group(1))
    return None


def leer_hoja(ws, anio_por_defecto):
    """Devuelve {(complejo, unidad): {fecha: texto}} de una hoja de mes."""
    mes = MESES.index(clave(ws.title)) + 1
    anio = anio_de_la_hoja(ws) or anio_por_defecto
    dias = calendar.monthrange(anio, mes)[1]

    # la fila de encabezado es la que dice "Carmela" y a la derecha el día 1
    encabezado = col_nombre = None
    for fila in ws.iter_rows(min_row=1, max_row=10):
        for i, c in enumerate(fila[:-1]):
            sig = fila[i + 1].value
            if isinstance(c.value, str) and clave(c.value) == "CARMELA" and sig in (1, 1.0):
                encabezado, col_nombre = c.row, c.column
                break
        if encabezado:
            break
    if not encabezado:
        raise SystemExit(f"Hoja {ws.title}: no encuentro la fila de días (la que dice Carmela, 1, 2, ...)")

    # columna -> día del mes, leída del propio encabezado
    columnas = {}
    for c in ws[encabezado]:
        if c.column > col_nombre and isinstance(c.value, (int, float)) and 1 <= c.value <= dias:
            columnas[c.column] = int(c.value)

    ocupado = {}
    complejo = "El Descanso"   # la planilla lista primero El Descanso y después Carmela
    numero_anterior = 0
    for fila in ws.iter_rows(min_row=encabezado + 2):
        nombre = fila[col_nombre - 1].value
        if not isinstance(nombre, str):
            continue
        primera = nombre.strip().splitlines()[0]
        if clave(primera).startswith("HAB"):
            break  # empiezan los totales
        m = re.match(r"^(Mono|Depa)\s*(\d+)", primera.strip(), re.I)
        if not m:
            continue
        numero = int(m.group(2))
        if numero < numero_anterior:
            complejo = "Carmela"
        numero_anterior = numero
        # control cruzado: Carmela escribe "Depa 01", El Descanso "Depa  8"
        con_cero = re.match(r"^Depa\s*0\d", primera.strip(), re.I) is not None
        if con_cero != (complejo == "Carmela"):
            raise SystemExit(f"Hoja {ws.title}: no puedo ubicar '{primera}' en un complejo")
        unidad = f"{m.group(1).capitalize()} {numero:02d}"

        for c in fila:
            dia = columnas.get(c.column)
            if dia and c.value not in (None, "") and str(c.value).strip():
                ocupado.setdefault((complejo, unidad), {})[dt.date(anio, mes, dia)] = str(c.value).strip()
    return ocupado, (anio, mes)


def estadias(ocupado):
    """Junta noches seguidas con el mismo contenido en una estadía."""
    salida = []
    desconocidos = set()
    for (complejo, unidad), noches in sorted(ocupado.items()):
        actual = None
        for fecha in sorted(noches):
            datos, conocido = interpretar(noches[fecha])
            if not conocido:
                desconocidos.add(noches[fecha])
            ident = (datos["tipo"], datos["huesped"], datos["empresa"], datos["notas"])
            if actual and actual["ident"] == ident and actual["hasta"] + dt.timedelta(days=1) == fecha:
                actual["hasta"] = fecha
                actual["textos"].add(noches[fecha])
            else:
                actual = {"complejo": complejo, "unidad": unidad, "ident": ident, "datos": datos,
                          "desde": fecha, "hasta": fecha, "textos": {noches[fecha]}}
                salida.append(actual)
    for e in salida:
        e["llegada"] = e["desde"]
        e["salida"] = e["hasta"] + dt.timedelta(days=1)
    return salida, desconocidos


# ─── carga en la base ───────────────────────────────────────────────

def id_empresa(con, nombre, aplicar):
    fila = con.execute("SELECT id FROM empresas WHERE upper(nombre) = upper(?)", (nombre,)).fetchone()
    if fila:
        return fila["id"]
    if not aplicar:
        return None
    cur = con.execute(
        "INSERT INTO empresas (nombre, notas, creado) VALUES (?, ?, ?)",
        (nombre, "Creada al importar la planilla de Excel", db.ahora()),
    )
    return cur.lastrowid


def main():
    p = argparse.ArgumentParser(description="Importa la planilla de ocupación de Excel al CRM")
    p.add_argument("planilla")
    p.add_argument("--aplicar", action="store_true", help="escribir en la base (sin esto solo muestra el plan)")
    p.add_argument("--tarifas", choices=["cero", "lista"], default="cero",
                   help="cero (por defecto): sin monto. lista: noches x tarifa del CRM con IVA")
    p.add_argument("--facturacion", choices=["pendiente", "no_aplica"], default="pendiente",
                   help="estado de facturación de las reservas que ya terminaron")
    p.add_argument("--sin-sheets", action="store_true", help="no actualizar la planilla de Google")
    p.add_argument("--base", help="ruta a otra base (para probar sobre una copia)")
    a = p.parse_args()

    if a.base:
        db.RUTA_DB = os.path.abspath(a.base)

    wb = openpyxl.load_workbook(a.planilla, data_only=True)
    anio_defecto = dt.date.today().year
    ocupado, meses = {}, []
    primer_dia = ultimo_dia = None
    for ws in wb.worksheets:
        if clave(ws.title) not in MESES:
            print(f"  (hoja '{ws.title}' ignorada: no es un mes)")
            continue
        datos, (anio, mes) = leer_hoja(ws, anio_defecto)
        meses.append((anio, mes))
        for k, noches in datos.items():
            ocupado.setdefault(k, {}).update(noches)
        d1 = dt.date(anio, mes, 1)
        d2 = dt.date(anio, mes, calendar.monthrange(anio, mes)[1])
        primer_dia = min(primer_dia or d1, d1)
        ultimo_dia = max(ultimo_dia or d2, d2)

    lista, desconocidos = estadias(ocupado)
    hoy = dt.date.today()

    con = db.conectar()
    deptos = {
        (f["complejo"], f["nombre"]): f
        for f in con.execute(
            "SELECT d.id, d.nombre, d.tarifa_neta, c.nombre AS complejo FROM departamentos d "
            "JOIN complejos c ON c.id = d.complejo_id"
        )
    }

    nuevas, repetidas, conflictos, faltan = [], [], [], []
    for e in lista:
        d = deptos.get((e["complejo"], e["unidad"]))
        if not d:
            faltan.append(e)
            continue
        e["depto_id"] = d["id"]
        llegada, salida = e["llegada"].isoformat(), e["salida"].isoformat()
        ya = con.execute(
            "SELECT id FROM reservas WHERE depto_id = ? AND llegada = ? AND salida = ? "
            "AND creado_por = ? AND estado != 'cancelada'",
            (d["id"], llegada, salida, USUARIO),
        ).fetchone()
        if ya:
            repetidas.append(e)
            continue
        choque = con.execute(
            "SELECT id, huesped, tipo, notas, llegada, salida FROM reservas "
            "WHERE depto_id = ? AND estado != 'cancelada' AND llegada < ? AND salida > ?",
            (d["id"], salida, llegada),
        ).fetchone()
        if choque:
            e["choque"] = dict(choque)
            conflictos.append(e)
            continue

        noches = (e["salida"] - e["llegada"]).days
        es_venta = e["datos"]["tipo"] == "reserva"
        e["noches"] = noches
        e["monto_lista"] = (float(db.tarifa_final(d["tarifa_neta"] or 0) * noches)
                            if es_venta and a.tarifas == "lista" else 0.0)
        avisos = []
        if e["llegada"] == primer_dia:
            avisos.append(f"ya ocupada antes del {primer_dia:%d/%m} según la planilla: confirmar llegada")
        if e["hasta"] == ultimo_dia:
            avisos.append(f"sigue ocupada después del {ultimo_dia:%d/%m} según la planilla: confirmar salida")
        e["avisos"] = avisos
        nuevas.append(e)

    # ─── plan ───────────────────────────────────────────────────────
    print(f"\nPlanilla: {os.path.basename(a.planilla)}  ·  meses: "
          + ", ".join(f"{MESES[m - 1].title()} {y}" for y, m in meses))
    print(f"Base: {db.RUTA_DB}")
    print(f"\nEstadías encontradas: {len(lista)}  ·  a cargar: {len(nuevas)}  ·  "
          f"ya importadas: {len(repetidas)}  ·  conflictos: {len(conflictos)}  ·  "
          f"unidades desconocidas: {len(faltan)}\n")
    total_lista = 0
    for e in nuevas:
        dd = e["datos"]
        quien = dd["huesped"] if dd["tipo"] == "reserva" else f"[{dd['tipo']}] {dd['notas']}"
        if dd["empresa"]:
            quien += f" ({dd['empresa']})"
        extra = f"  · {dd['requerimientos']}" if dd["requerimientos"] else ""
        monto = f"  $ {e['monto_lista']:>12,.0f}".replace(",", ".") if e["monto_lista"] else " " * 16
        total_lista += e["monto_lista"]
        print(f"  {e['complejo'][:11]:<11} {e['unidad']}  {e['llegada']:%d/%m} → {e['salida']:%d/%m}"
              f"  {e['noches']:>2} n {monto}  {quien}{extra}")
        for av in e["avisos"]:
            print(f"  {'':<33}⚠ {av}")
    if total_lista:
        print(f"\n  Total a tarifa de lista del CRM (con IVA): $ {total_lista:,.0f}".replace(",", "."))
    for e in conflictos:
        c = e["choque"]
        print(f"\n  CONFLICTO {e['complejo']} {e['unidad']} {e['llegada']:%d/%m}→{e['salida']:%d/%m} "
              f"'{'/'.join(sorted(e['textos']))}' choca con la reserva #{c['id']} "
              f"({c['huesped'] or c['notas'] or c['tipo']}, {c['llegada']} → {c['salida']}). No se carga.")
    for e in faltan:
        print(f"\n  SIN UNIDAD: {e['complejo']} {e['unidad']} no existe en el CRM. No se carga.")
    for t in sorted(desconocidos):
        print(f"\n  TEXTO NO RECONOCIDO: '{t}' — se carga como reserva a ese nombre. Revisalo.")

    if not a.aplicar:
        print("\nNo se escribió nada. Para cargarlo, repetí el comando con --aplicar")
        con.close()
        return

    # ─── escritura ──────────────────────────────────────────────────
    ids = []
    for e in nuevas:
        dd = e["datos"]
        es_venta = dd["tipo"] == "reserva"
        empresa_id = id_empresa(con, dd["empresa"], True) if dd["empresa"] else None
        monto = e["monto_lista"]
        notas = [dd["notas"]] if dd["notas"] else []
        notas += e["avisos"]
        notas.append(f"Importada de la planilla {os.path.basename(a.planilla)}")
        terminada = e["salida"] <= hoy
        facturacion = a.facturacion if (es_venta and terminada) else ("pendiente" if es_venta else "no_aplica")
        cur = con.execute(
            """INSERT INTO reservas (tipo, depto_id, empresa_id, huesped, adultos, requerimientos,
                 llegada, salida, estado, tarifa_total, moneda, origen, facturacion, notas,
                 creado_por, creado, modificado)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'sin_sena', ?, 'ARS', 'Otro', ?, ?, ?, ?, ?)""",
            (dd["tipo"], e["depto_id"], empresa_id, dd["huesped"], dd["adultos"], dd["requerimientos"],
             e["llegada"].isoformat(), e["salida"].isoformat(), monto, facturacion,
             " · ".join(notas) if dd["tipo"] == "reserva" else dd["notas"],
             USUARIO, db.ahora(), db.ahora()),
        )
        ids.append(cur.lastrowid)
        con.execute(
            "INSERT INTO historial (fecha, usuario, accion, entidad, entidad_id, detalle) VALUES (?, ?, ?, ?, ?, ?)",
            (db.ahora(), USUARIO, "crear", "reserva", cur.lastrowid,
             f"importada de {os.path.basename(a.planilla)}: {e['unidad']} {e['llegada']}→{e['salida']}"),
        )
    con.commit()
    print(f"\nCargadas {len(ids)} reservas (#{min(ids) if ids else '-'} a #{max(ids) if ids else '-'}).")

    if a.sin_sheets or not ids:
        con.close()
        return

    import app
    import sheets
    if not sheets.configurado():
        print("Google Sheets no está configurado: no se actualizó la planilla.")
        con.close()
        return
    marcas = ",".join("?" * len(ids))
    datos = [app.fila_reserva(con, f)
             for f in con.execute(app.CONSULTA_RESERVAS + f" WHERE r.id IN ({marcas})", ids)]
    con.close()
    print("Actualizando la planilla de Google...")
    nuevas_g, act_g = sheets.volcar(datos)
    print(f"  Log: {nuevas_g} filas nuevas, {act_g} actualizadas.")
    sheets.pintar_meses([r["llegada"] for r in datos] + [r["salida"] for r in datos])
    print("  Grillas de los meses repintadas.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
