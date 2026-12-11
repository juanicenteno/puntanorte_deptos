# -*- coding: utf-8 -*-
"""
Exportaciones del CRM: un Excel con tres hojas (Resumen, Reservas y Plano de
ocupación) y un informe HTML imprimible a PDF desde el navegador.

Todo se filtra por rango de fechas, y se elige si entran las canceladas.
"""

import calendar
import datetime as dt
import html
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

import db

NAVY = "14242E"
GOLD = "B08D57"
GOLD_LT = "C9A96E"
CREAM = "F5F2EC"
FINDE = "EFE9DC"
INTERNO = "D9D2C5"
VERDE = "3F9960"
NARANJA = "E8A13C"
ROJO = "B3391F"

DIAS_SEM = ["LU", "MA", "MI", "JU", "VI", "SA", "DO"]

COLOR_ESTADO = {"con_sena": VERDE, "sin_sena": NARANJA, "cancelada": ROJO}
COLOR_TIPO = {"bloqueo": "8A8A8A", "interna": "6B5A8A", "mantenimiento": "8A6F4D"}

ETIQUETA_ESTADO = {
    "sin_sena": "Sin seña",
    "con_sena": "Con seña",
    "cancelada": "Cancelada",
}
ETIQUETA_TIPO = {
    "reserva": "Reserva",
    "bloqueo": "Bloqueo",
    "interna": "Ocupación interna",
    "mantenimiento": "Mantenimiento",
}

borde = Side(style="thin", color="C9C2B4")
BORDE = Border(left=borde, right=borde, top=borde, bottom=borde)
CENTRO = Alignment(horizontal="center", vertical="center", wrap_text=True)
IZQ = Alignment(horizontal="left", vertical="center", wrap_text=True)


def _f(iso):
    s = str(iso or "")[:10]
    try:
        a, m, d = s.split("-")
        return f"{d}/{m}/{a}"
    except ValueError:
        return s


def titular(r):
    """Qué mostrar en la columna del titular: el huésped, o el motivo del
    bloqueo si no es una venta."""
    if r["tipo"] != "reserva":
        return r.get("notas") or ETIQUETA_TIPO.get(r["tipo"], r["tipo"])
    return r.get("huesped") or ""


def etiqueta_estado(r):
    if r["tipo"] != "reserva":
        base = ETIQUETA_TIPO.get(r["tipo"], r["tipo"])
        return base + (" (cancelado)" if r["estado"] == "cancelada" else "")
    return ETIQUETA_ESTADO.get(r["estado"], r["estado"])


def noches_de(r, desde=None, hasta=None):
    """Noches de la reserva; si se pasa un rango, solo las que caen adentro."""
    try:
        d1 = dt.date.fromisoformat(r["llegada"])
        d2 = dt.date.fromisoformat(r["salida"])
    except (ValueError, TypeError):
        return 0
    if desde:
        d1 = max(d1, dt.date.fromisoformat(desde))
    if hasta:
        d2 = min(d2, dt.date.fromisoformat(hasta))
    return max(0, (d2 - d1).days)


# ─── datos ──────────────────────────────────────────────────────────

def datos(con, consulta_reservas, fila_reserva, desde, hasta,
          canceladas=False, complejo_id=0):
    """Junta todo lo que necesitan las exportaciones."""
    cond = ["r.llegada < ?", "r.salida > ?"]
    params = [hasta, desde]
    if not canceladas:
        cond.append("r.estado != 'cancelada'")
    if complejo_id:
        cond.append("c.id = ?")
        params.append(complejo_id)

    filas = con.execute(
        consulta_reservas + " WHERE " + " AND ".join(cond) + " ORDER BY r.llegada, c.id, d.nombre",
        params,
    ).fetchall()
    reservas = [fila_reserva(con, f) for f in filas]

    unidades = [
        dict(u)
        for u in con.execute(
            """SELECT d.id, d.nombre, d.tipologia, d.capacidad, d.vendible,
                      c.id AS complejo_id, c.nombre AS complejo
               FROM departamentos d JOIN complejos c ON c.id = d.complejo_id
               WHERE d.activo = 1 AND c.publicado = 1
               ORDER BY c.id, d.id"""
        )
    ]
    if complejo_id:
        unidades = [u for u in unidades if u["complejo_id"] == complejo_id]

    adjuntos = {}
    for a in con.execute("SELECT reserva_id, count(*) n FROM adjuntos GROUP BY reserva_id"):
        adjuntos[a["reserva_id"]] = a["n"]

    return {"reservas": reservas, "unidades": unidades, "adjuntos": adjuntos,
            "desde": desde, "hasta": hasta, "canceladas": canceladas}


def resumen(d):
    """Números del período: ocupación, ingresos y cortes por complejo."""
    desde = dt.date.fromisoformat(d["desde"])
    hasta = dt.date.fromisoformat(d["hasta"])
    dias = max(1, (hasta - desde).days)
    vendibles = [u for u in d["unidades"] if u["vendible"]]
    disponibles = len(vendibles) * dias

    ventas = [r for r in d["reservas"]
              if r["tipo"] == "reserva" and r["estado"] != "cancelada"]
    noches = sum(noches_de(r, d["desde"], d["hasta"]) for r in ventas)

    por_complejo = {}
    for u in vendibles:
        por_complejo.setdefault(u["complejo"], {
            "unidades": 0, "noches": 0, "ingresos": 0.0, "reservas": 0})
        por_complejo[u["complejo"]]["unidades"] += 1
    for r in ventas:
        c = por_complejo.setdefault(r["complejo"], {
            "unidades": 0, "noches": 0, "ingresos": 0.0, "reservas": 0})
        c["noches"] += noches_de(r, d["desde"], d["hasta"])
        c["ingresos"] += r.get("total", r["tarifa_total"])  # estadía + consumos
        c["reservas"] += 1
    for nombre, c in por_complejo.items():
        tope = c["unidades"] * dias
        c["ocupacion"] = (c["noches"] / tope * 100) if tope else 0

    def contar(campo):
        salida = {}
        for r in ventas:
            salida[r.get(campo) or "Sin dato"] = salida.get(r.get(campo) or "Sin dato", 0) + 1
        return dict(sorted(salida.items(), key=lambda x: -x[1]))

    return {
        "dias": dias,
        "unidades": len(vendibles),
        "noches_disponibles": disponibles,
        "noches_vendidas": noches,
        "ocupacion": (noches / disponibles * 100) if disponibles else 0,
        "reservas": len(ventas),
        "canceladas": len([r for r in d["reservas"] if r["estado"] == "cancelada"]),
        "ingresos": sum(r.get("total", r["tarifa_total"]) for r in ventas),
        "cobrado": sum(r["pagado"] for r in ventas),
        "por_cobrar": sum(r["saldo"] for r in ventas),
        "sin_facturar": sum(1 for r in ventas if r["facturacion"] == "pendiente"),
        "por_complejo": por_complejo,
        "por_origen": contar("origen"),
        "por_motivo": contar("motivo"),
    }


# ─── Excel ──────────────────────────────────────────────────────────

def _titulo(ws, fila, texto, ancho):
    ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=ancho)
    c = ws.cell(row=fila, column=1, value=texto)
    c.font = Font(bold=True, size=11, color=GOLD_LT)
    c.fill = PatternFill("solid", start_color=NAVY)
    c.alignment = IZQ
    ws.row_dimensions[fila].height = 20


def _hoja_resumen(wb, d, res):
    ws = wb.create_sheet("Resumen")
    ws.column_dimensions["A"].width = 34
    for col in "BCDE":
        ws.column_dimensions[col].width = 17

    ws["A1"] = "PUNTA NORTE DEPTOS · Informe de ocupación"
    ws["A1"].font = Font(bold=True, size=14, color=NAVY)
    ws["A2"] = (f"Del {_f(d['desde'])} al {_f(d['hasta'])} · {res['dias']} días · "
                f"{res['unidades']} unidades vendibles"
                + ("" if d["canceladas"] else " · sin incluir canceladas"))
    ws["A2"].font = Font(size=10, color="7A7262")

    f = 4
    _titulo(ws, f, "OCUPACIÓN", 5); f += 1
    for k, v, fmt in [
        ("Noches disponibles", res["noches_disponibles"], "0"),
        ("Noches vendidas", res["noches_vendidas"], "0"),
        ("Ocupación", res["ocupacion"] / 100, "0.0%"),
        ("Reservas", res["reservas"], "0"),
        ("Canceladas en el período", res["canceladas"], "0"),
    ]:
        ws.cell(row=f, column=1, value=k).font = Font(size=10)
        c = ws.cell(row=f, column=2, value=v)
        c.number_format = fmt
        c.font = Font(bold=True, size=10)
        f += 1

    f += 1
    _titulo(ws, f, "DINERO", 5); f += 1
    for k, v in [
        ("Facturación del período", res["ingresos"]),
        ("Cobrado", res["cobrado"]),
        ("Pendiente de cobro", res["por_cobrar"]),
    ]:
        ws.cell(row=f, column=1, value=k).font = Font(size=10)
        c = ws.cell(row=f, column=2, value=v)
        c.number_format = '"$"#,##0'
        c.font = Font(bold=True, size=10, color=ROJO if k == "Pendiente de cobro" else NAVY)
        f += 1
    ws.cell(row=f, column=1, value="Reservas sin facturar").font = Font(size=10)
    ws.cell(row=f, column=2, value=res["sin_facturar"]).font = Font(bold=True, size=10)
    f += 2

    _titulo(ws, f, "POR COMPLEJO", 5); f += 1
    for i, k in enumerate(["Complejo", "Unidades", "Noches", "Ocupación", "Facturación"]):
        c = ws.cell(row=f, column=i + 1, value=k)
        c.font = Font(bold=True, size=9)
        c.border = BORDE
    f += 1
    for nombre, c in res["por_complejo"].items():
        ws.cell(row=f, column=1, value=nombre).font = Font(size=10)
        ws.cell(row=f, column=2, value=c["unidades"])
        ws.cell(row=f, column=3, value=c["noches"])
        celda = ws.cell(row=f, column=4, value=c["ocupacion"] / 100)
        celda.number_format = "0.0%"
        celda = ws.cell(row=f, column=5, value=c["ingresos"])
        celda.number_format = '"$"#,##0'
        f += 1

    f += 1
    _titulo(ws, f, "DE DÓNDE VIENEN", 5); f += 1
    for titulo, datos_corte in [("Origen", res["por_origen"]), ("Motivo", res["por_motivo"])]:
        ws.cell(row=f, column=1, value=titulo).font = Font(bold=True, size=9)
        f += 1
        for k, v in datos_corte.items():
            ws.cell(row=f, column=1, value=f"   {k}").font = Font(size=10)
            ws.cell(row=f, column=2, value=v)
            f += 1
    return ws


def _hoja_reservas(wb, d):
    ws = wb.create_sheet("Reservas")
    columnas = [
        ("N°", 7), ("Titular", 24), ("Empresa", 20), ("Complejo", 15), ("Unidad", 12),
        ("Tipología", 18), ("Estado", 17), ("Check-in", 11), ("Check-out", 11),
        ("Noches", 8), ("Adultos", 8), ("Menores", 8), ("Motivo", 10),
        ("Tarifa", 14), ("Consumos", 12), ("Pagado", 13), ("Saldo", 13), ("Facturación", 14),
        ("Origen", 13), ("Adjuntos", 9), ("Cargó", 12), ("Observaciones", 34),
    ]
    for i, (titulo, ancho) in enumerate(columnas, start=1):
        c = ws.cell(row=1, column=i, value=titulo)
        c.font = Font(bold=True, color="FFFFFF", size=9)
        c.fill = PatternFill("solid", start_color=NAVY)
        c.alignment = CENTRO
        c.border = BORDE
        ws.column_dimensions[get_column_letter(i)].width = ancho
    ws.row_dimensions[1].height = 22
    ws.freeze_panes = "A2"

    f = 2
    for r in d["reservas"]:
        obs = " · ".join(x for x in [r.get("requerimientos"), r.get("notas")] if x)
        valores = [
            r["id"], titular(r), r.get("empresa") or "",
            r["complejo"], r["depto"], r.get("tipologia") or "", etiqueta_estado(r),
            _f(r["llegada"]), _f(r["salida"]), noches_de(r),
            r["adultos"] if r["tipo"] == "reserva" else "",
            r["menores"] if r["tipo"] == "reserva" else "",
            r.get("motivo") or "",
            r["tarifa_total"] if r["tipo"] == "reserva" else "",
            r.get("consumos", 0) if r["tipo"] == "reserva" else "",
            r["pagado"] if r["tipo"] == "reserva" else "",
            r["saldo"] if r["tipo"] == "reserva" else "",
            {"pendiente": "Pendiente", "facturada": f"Facturada {r.get('nro_factura','')}".strip(),
             "no_aplica": "No aplica"}.get(r["facturacion"], ""),
            r.get("origen") or "", d["adjuntos"].get(r["id"], 0),
            r.get("creado_por") or "", obs,
        ]
        for i, v in enumerate(valores, start=1):
            c = ws.cell(row=f, column=i, value=v)
            c.font = Font(size=9)
            c.border = BORDE
            if i in (14, 15, 16, 17):
                c.number_format = '"$"#,##0'
        color = COLOR_TIPO.get(r["tipo"]) or COLOR_ESTADO.get(r["estado"], "")
        if color:
            c = ws.cell(row=f, column=7)
            c.fill = PatternFill("solid", start_color=color)
            c.font = Font(size=9, bold=True, color="FFFFFF")
        if r["estado"] == "cancelada":
            for i in range(1, len(valores) + 1):
                ws.cell(row=f, column=i).font = Font(size=9, strike=True, color="999999")
        f += 1

    if f > 2:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(columnas))}{f - 1}"
        # totales al pie
        for col, etiqueta in [(13, "TOTALES"), (14, None), (15, None), (16, None), (17, None)]:
            c = ws.cell(row=f, column=col)
            if etiqueta:
                c.value = etiqueta
            else:
                letra = get_column_letter(col)
                c.value = f"=SUBTOTAL(109,{letra}2:{letra}{f-1})"
                c.number_format = '"$"#,##0'
            c.font = Font(bold=True, size=10)
            c.border = Border(top=Side(style="double", color=NAVY))
    return ws


def _hoja_plano(wb, d):
    ws = wb.create_sheet("Plano de ocupación")
    desde = dt.date.fromisoformat(d["desde"])
    hasta = dt.date.fromisoformat(d["hasta"])
    dias = (hasta - desde).days
    if dias < 1 or dias > 200:
        dias = min(max(dias, 1), 200)

    ws.cell(row=1, column=1, value=f"Plano de ocupación · {_f(d['desde'])} al {_f(d['hasta'])}")
    ws.cell(row=1, column=1).font = Font(bold=True, size=13, color=NAVY)

    ws.cell(row=2, column=1, value="Unidad").font = Font(bold=True, color="FFFFFF", size=10)
    ws.cell(row=2, column=1).fill = PatternFill("solid", start_color=NAVY)
    ws.cell(row=3, column=1).fill = PatternFill("solid", start_color=NAVY)
    ws.column_dimensions["A"].width = 28

    for i in range(dias):
        fecha = desde + dt.timedelta(days=i)
        finde = fecha.weekday() >= 5
        col = i + 2
        for fila, valor, size in [(2, fecha.day, 10), (3, DIAS_SEM[fecha.weekday()], 8)]:
            c = ws.cell(row=fila, column=col, value=valor)
            c.font = Font(bold=True, color="FFFFFF", size=size)
            c.fill = PatternFill("solid", start_color=GOLD if finde else NAVY)
            c.alignment = CENTRO
            c.border = BORDE
        ws.column_dimensions[get_column_letter(col)].width = 13

    # dónde va cada unidad
    fila_de = {}
    f = 4
    complejo_actual = None
    for u in d["unidades"]:
        if u["complejo"] != complejo_actual:
            complejo_actual = u["complejo"]
            ws.merge_cells(start_row=f, start_column=1, end_row=f, end_column=dias + 1)
            c = ws.cell(row=f, column=1, value=complejo_actual.upper())
            c.font = Font(bold=True, size=10, color=GOLD_LT)
            c.fill = PatternFill("solid", start_color=NAVY)
            c.alignment = IZQ
            f += 1
        etiqueta = u["nombre"] + ("" if u["vendible"] else "  (USO INTERNO)")
        if u["capacidad"]:
            etiqueta += f"\n{u['tipologia']} · {u['capacidad']} pax"
        c = ws.cell(row=f, column=1, value=etiqueta)
        c.font = Font(bold=True, size=9, color=NAVY if u["vendible"] else "7A7262")
        c.fill = PatternFill("solid", start_color=CREAM if u["vendible"] else INTERNO)
        c.alignment = IZQ
        c.border = BORDE
        ws.row_dimensions[f].height = 28
        for i in range(dias):
            finde = (desde + dt.timedelta(days=i)).weekday() >= 5
            c = ws.cell(row=f, column=i + 2)
            c.border = BORDE
            c.alignment = CENTRO
            c.font = Font(size=8)
            if not u["vendible"]:
                c.fill = PatternFill("solid", start_color=INTERNO)
            elif finde:
                c.fill = PatternFill("solid", start_color=FINDE)
        fila_de[u["id"]] = f
        f += 1

    for r in d["reservas"]:
        if r["estado"] == "cancelada":
            continue
        n = fila_de.get(r["depto_id"])
        if not n:
            continue
        try:
            d1 = max(dt.date.fromisoformat(r["llegada"]), desde)
            d2 = min(dt.date.fromisoformat(r["salida"]) - dt.timedelta(days=1),
                     desde + dt.timedelta(days=dias - 1))
        except (ValueError, TypeError):
            continue
        if d2 < d1:
            continue
        color = COLOR_TIPO.get(r["tipo"]) or COLOR_ESTADO.get(r["estado"], "8A8A8A")
        texto = r["huesped"] or r.get("notas") or ETIQUETA_TIPO.get(r["tipo"], "")
        if r.get("empresa"):
            texto = f"{texto} ({r['empresa']})"
        for i in range((d2 - d1).days + 1):
            col = (d1 - desde).days + i + 2
            c = ws.cell(row=n, column=col, value=texto)
            c.fill = PatternFill("solid", start_color=color)
            c.font = Font(size=8, bold=True, color="FFFFFF")
            c.alignment = CENTRO
            c.border = BORDE

    ws.freeze_panes = "B4"
    return ws


def excel(d, res):
    """Devuelve el .xlsx en memoria."""
    wb = Workbook()
    wb.remove(wb.active)
    _hoja_resumen(wb, d, res)
    _hoja_reservas(wb, d)
    _hoja_plano(wb, d)
    wb.active = 0
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


# ─── informe HTML (para imprimir a PDF) ─────────────────────────────

def _e(v):
    return html.escape(str(v)) if v not in (None, "") else ""


def plata(n):
    return f"$ {abs(round(n)):,}".replace(",", ".") if n >= 0 else f"-$ {abs(round(n)):,}".replace(",", ".")


ESTILOS_INFORME = """
@page { size: A4 landscape; margin: 12mm; }
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: 'Jost','Segoe UI',Arial,sans-serif; color: #14242e; font-size: 11px;
  background: #f1efea; padding: 20px; }
.hoja { max-width: 1180px; margin: 0 auto; background: #fff; padding: 28px 32px;
  box-shadow: 0 6px 30px rgba(0,0,0,.12); }
.cab { display: flex; justify-content: space-between; align-items: flex-end;
  border-bottom: 2px solid #b08d57; padding-bottom: 12px; margin-bottom: 18px; }
.cab img { height: 40px; }
h1 { font-family: 'Cormorant Garamond',Georgia,serif; font-size: 20px; font-weight: 600; }
.periodo { font-size: 11px; color: #6b6459; }
h2 { font-family: 'Cormorant Garamond',Georgia,serif; font-size: 15px; font-weight: 600;
  margin: 18px 0 8px; padding-bottom: 4px; border-bottom: 1px solid #e7e1d6; }
.tarjetas { display: grid; grid-template-columns: repeat(5,1fr); gap: 10px; }
.tarjeta { border: 1px solid #e7e1d6; border-top: 2px solid #b08d57; padding: 10px 12px; }
.tarjeta .k { font-size: 8px; letter-spacing: .1em; text-transform: uppercase; color: #8a8378; }
.tarjeta .v { font-family: 'Cormorant Garamond',Georgia,serif; font-size: 21px; font-weight: 600; }
table { width: 100%; border-collapse: collapse; margin-top: 4px; }
th { text-align: left; font-size: 8px; letter-spacing: .1em; text-transform: uppercase;
  color: #fff; background: #14242e; padding: 6px; }
td { padding: 5px 6px; border-bottom: 1px solid #f0ece2; font-size: 10px; }
td.num, th.num { text-align: right; white-space: nowrap; }
tr.cancel td { text-decoration: line-through; color: #999; }
.chip { display: inline-block; color: #fff; font-size: 8px; padding: 1px 6px; border-radius: 8px; }
.pie { margin-top: 20px; padding-top: 10px; border-top: 1px solid #e7e1d6;
  font-size: 10px; color: #6b6459; display: flex; justify-content: space-between; }
.barra { max-width: 1180px; margin: 0 auto 12px; display: flex; gap: 10px; }
.barra button { font: inherit; font-size: 12px; padding: 9px 18px; cursor: pointer;
  border: 1px solid #14242e; background: #14242e; color: #fff; border-radius: 4px; }
@media print { body { background:#fff; padding:0 } .hoja { box-shadow:none; padding:0; max-width:none }
  .barra { display:none } tr { break-inside: avoid } }
"""


def informe_html(d, res):
    filas = ""
    for r in d["reservas"]:
        color = COLOR_TIPO.get(r["tipo"]) or COLOR_ESTADO.get(r["estado"], "8a8a8a")
        es_reserva = r["tipo"] == "reserva"
        # fuera del f-string: Python 3.11 (el del VPS) no admite barras
        # invertidas dentro de las llaves
        empresa = ""
        if r.get("empresa"):
            empresa = f"<br><span style='color:#8a8378'>{_e(r['empresa'])}</span>"
        filas += (
            f"<tr class=\"{'cancel' if r['estado'] == 'cancelada' else ''}\">"
            f"<td>{r['id']}</td>"
            f"<td><b>{_e(titular(r))}</b>"
            f"{empresa}</td>"
            f"<td>{_e(r['complejo'])} · {_e(r['depto'])}</td>"
            f"<td>{_f(r['llegada'])}</td><td>{_f(r['salida'])}</td>"
            f"<td class='num'>{noches_de(r)}</td>"
            f"<td><span class='chip' style='background:#{color}'>{etiqueta_estado(r)}</span></td>"
            f"<td class='num'>{plata(r.get('total', r['tarifa_total'])) if es_reserva else '—'}</td>"
            f"<td class='num'>{plata(r['saldo']) if es_reserva else '—'}</td>"
            f"<td>{_e(r.get('origen'))}</td>"
            f"<td>{_e(r.get('creado_por'))}</td>"
            "</tr>"
        )

    comp = "".join(
        f"<tr><td>{_e(k)}</td><td class='num'>{c['unidades']}</td>"
        f"<td class='num'>{c['noches']}</td><td class='num'>{c['ocupacion']:.1f}%</td>"
        f"<td class='num'>{plata(c['ingresos'])}</td></tr>"
        for k, c in res["por_complejo"].items()
    )

    def tarjeta(k, v):
        return f"<div class='tarjeta'><div class='k'>{k}</div><div class='v'>{v}</div></div>"

    return f"""<!doctype html><html lang="es-AR"><head><meta charset="utf-8">
<title>Informe {_f(d['desde'])} al {_f(d['hasta'])} · Punta Norte Deptos</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600&family=Jost:wght@300;400;500;600&display=swap" rel="stylesheet">
<style>{ESTILOS_INFORME}</style></head><body>
<div class="barra"><button onclick="window.print()">Descargar PDF / Imprimir</button></div>
<div class="hoja">
  <div class="cab">
    <div><img src="/img/logo.webp" alt="Punta Norte Deptos"></div>
    <div style="text-align:right">
      <h1>Informe de ocupación</h1>
      <div class="periodo">Del {_f(d['desde'])} al {_f(d['hasta'])} · {res['dias']} días
        {'· incluye canceladas' if d['canceladas'] else '· sin canceladas'}</div>
    </div>
  </div>

  <div class="tarjetas">
    {tarjeta("Ocupación", f"{res['ocupacion']:.0f}%")}
    {tarjeta("Noches vendidas", f"{res['noches_vendidas']} / {res['noches_disponibles']}")}
    {tarjeta("Reservas", res["reservas"])}
    {tarjeta("Facturación", plata(res["ingresos"]))}
    {tarjeta("Por cobrar", plata(res["por_cobrar"]))}
  </div>

  <h2>Por complejo</h2>
  <table><thead><tr><th>Complejo</th><th class="num">Unidades</th><th class="num">Noches</th>
  <th class="num">Ocupación</th><th class="num">Facturación</th></tr></thead><tbody>{comp}</tbody></table>

  <h2>Reservas del período ({len(d['reservas'])})</h2>
  <table><thead><tr><th>N°</th><th>Titular</th><th>Unidad</th><th>Entrada</th><th>Salida</th>
  <th class="num">Noches</th><th>Estado</th><th class="num">Tarifa</th><th class="num">Saldo</th>
  <th>Origen</th><th>Cargó</th></tr></thead><tbody>{filas}</tbody></table>

  <div class="pie">
    <div>{db.NEGOCIO['nombre']} · {db.NEGOCIO['web']}</div>
    <div>Generado el {dt.datetime.now().strftime('%d/%m/%Y %H:%M')}</div>
  </div>
</div></body></html>"""
