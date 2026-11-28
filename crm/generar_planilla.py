# -*- coding: utf-8 -*-
"""
Genera la planilla de ocupación de Punta Norte Deptos (.xlsx) para que
operación la suba a Google Drive.

Estructura (misma lógica que la planilla que ya usan):
  · Una hoja por mes con la grilla  unidades x días
  · Hoja LOG_RESERVAS: listado plano, es la que sincroniza el CRM
  · Hoja REFERENCIAS: tarifas, estados y cómo se usa

El inventario sale de db.SEED_COMPLEJOS, así que si cambian las unidades
se regenera corriendo:  python generar_planilla.py
"""

import calendar
import datetime as dt
import os

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

import db

SALIDA = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "planilla-ocupacion-punta-norte.xlsx",
)

# Arranca en el mes en curso y cubre 14 meses hacia adelante
_HOY = dt.date.today()
PRIMER_MES = (_HOY.year, _HOY.month)
CANT_MESES = 14

# Paleta de la marca
NAVY = "14242E"
GOLD = "B08D57"
GOLD_LT = "C9A96E"
CREAM = "F5F2EC"
STONE = "E7E1D6"
FINDE = "EFE9DC"
INTERNO = "D9D2C5"

MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO",
         "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]
DIAS = ["LU", "MA", "MI", "JU", "VI", "SA", "DO"]  # weekday(): lunes = 0

borde_fino = Side(style="thin", color="C9C2B4")
BORDE = Border(left=borde_fino, right=borde_fino, top=borde_fino, bottom=borde_fino)

CENTRO = Alignment(horizontal="center", vertical="center", wrap_text=True)
IZQ = Alignment(horizontal="left", vertical="center", wrap_text=True)


def unidades_publicadas():
    """[(complejo, unidad, tipologia, camas, pax, vendible)] de los complejos publicados."""
    filas = []
    for nombre, _ubic, publicado, unidades in db.SEED_COMPLEJOS:
        if not publicado:
            continue  # Las Grutas no entra: se gestiona aparte
        for unidad, tipologia, camas, pax, vendible in unidades:
            filas.append((nombre, unidad, tipologia, camas, pax, vendible))
    return filas


def hoja_mes(wb, anio, mes, filas):
    ws = wb.create_sheet(f"{MESES[mes - 1]} {anio}")
    dias_mes = calendar.monthrange(anio, mes)[1]

    # fila 1: título
    ws.cell(row=1, column=1, value=f"{MESES[mes - 1]} {anio}")
    ws.cell(row=1, column=1).font = Font(bold=True, size=13, color=NAVY)

    # filas 2 y 3: número de día y día de la semana
    ws.cell(row=2, column=1, value="Unidad").font = Font(bold=True, color="FFFFFF", size=10)
    ws.cell(row=2, column=1).fill = PatternFill("solid", start_color=NAVY)
    ws.cell(row=2, column=1).alignment = CENTRO
    ws.cell(row=3, column=1).fill = PatternFill("solid", start_color=NAVY)

    for d in range(1, dias_mes + 1):
        fecha = dt.date(anio, mes, d)
        finde = fecha.weekday() >= 5
        col = d + 1

        c = ws.cell(row=2, column=col, value=d)
        c.font = Font(bold=True, color="FFFFFF", size=10)
        c.fill = PatternFill("solid", start_color=GOLD if finde else NAVY)
        c.alignment = CENTRO
        c.border = BORDE

        c = ws.cell(row=3, column=col, value=DIAS[fecha.weekday()])
        c.font = Font(bold=True, color="FFFFFF", size=8)
        c.fill = PatternFill("solid", start_color=GOLD if finde else NAVY)
        c.alignment = CENTRO
        c.border = BORDE

        ws.column_dimensions[get_column_letter(col)].width = 13

    ws.column_dimensions["A"].width = 30
    ws.row_dimensions[2].height = 18
    ws.row_dimensions[3].height = 14

    # cuerpo: un bloque por complejo
    fila = 4
    complejo_actual = None
    for complejo, unidad, tipologia, camas, pax, vendible in filas:
        if complejo != complejo_actual:
            complejo_actual = complejo
            ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=dias_mes + 1)
            c = ws.cell(row=fila, column=1, value=complejo.upper())
            c.font = Font(bold=True, color=GOLD_LT, size=10)
            c.fill = PatternFill("solid", start_color=NAVY)
            c.alignment = IZQ
            ws.row_dimensions[fila].height = 17
            fila += 1

        etiqueta = unidad if vendible else f"{unidad}  (USO INTERNO)"
        if pax:
            etiqueta += f"\n{tipologia} · {pax} pax"
        elif tipologia:
            etiqueta += f"\n{tipologia}"
        c = ws.cell(row=fila, column=1, value=etiqueta)
        c.font = Font(bold=True, size=9, color=NAVY if vendible else "7A7262")
        c.fill = PatternFill("solid", start_color=CREAM if vendible else INTERNO)
        c.alignment = IZQ
        c.border = BORDE
        ws.row_dimensions[fila].height = 30

        for d in range(1, dias_mes + 1):
            finde = dt.date(anio, mes, d).weekday() >= 5
            c = ws.cell(row=fila, column=d + 1)
            c.border = BORDE
            c.alignment = CENTRO
            c.font = Font(size=9)
            if not vendible:
                c.fill = PatternFill("solid", start_color=INTERNO)
            elif finde:
                c.fill = PatternFill("solid", start_color=FINDE)
        fila += 1

    ws.freeze_panes = "B4"
    return ws


def hoja_log(wb):
    ws = wb.create_sheet("LOG_RESERVAS")
    columnas = [
        ("Fecha carga", 17), ("N° reserva", 11), ("Titular", 26), ("Empresa", 22),
        ("Complejo", 16), ("Unidad", 13), ("Tipología", 19), ("Adultos", 9),
        ("Menores", 9), ("Check-in", 12), ("Check-out", 12), ("Noches", 8),
        ("Motivo", 11), ("Estado", 15), ("Tarifa total", 14), ("Pagado", 13),
        ("Saldo", 13), ("Facturación", 13), ("Origen", 13), ("Observaciones", 40),
    ]
    for i, (titulo, ancho) in enumerate(columnas, start=1):
        c = ws.cell(row=1, column=i, value=titulo)
        c.font = Font(bold=True, color="FFFFFF", size=10)
        c.fill = PatternFill("solid", start_color=NAVY)
        c.alignment = CENTRO
        c.border = BORDE
        ws.column_dimensions[get_column_letter(i)].width = ancho
    ws.row_dimensions[1].height = 22
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(columnas))}1"
    return ws


def hoja_referencias(wb, filas):
    ws = wb.create_sheet("REFERENCIAS", 0)
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 22
    ws.column_dimensions["C"].width = 54

    def titulo(fila, texto):
        ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=3)
        c = ws.cell(row=fila, column=1, value=texto)
        c.font = Font(bold=True, color=GOLD_LT, size=11)
        c.fill = PatternFill("solid", start_color=NAVY)
        c.alignment = IZQ
        ws.row_dimensions[fila].height = 20

    def linea(fila, a, b="", c_=""):
        ws.cell(row=fila, column=1, value=a).font = Font(bold=True, size=10)
        ws.cell(row=fila, column=2, value=b).font = Font(size=10)
        ws.cell(row=fila, column=3, value=c_).font = Font(size=10)
        ws.cell(row=fila, column=3).alignment = IZQ

    ws.cell(row=1, column=1, value="PUNTA NORTE DEPTOS · Planilla de ocupación")
    ws.cell(row=1, column=1).font = Font(bold=True, size=14, color=NAVY)
    ws.cell(row=2, column=1, value="Playas Doradas, Sierra Grande, Río Negro")
    ws.cell(row=2, column=1).font = Font(size=10, color="7A7262")

    f = 4
    titulo(f, "CÓMO SE USA"); f += 1
    for texto in [
        "Cada hoja es un mes: las filas son las unidades y las columnas los días.",
        "En la celda del día se escribe el apellido del huésped (o la empresa).",
        "Los fines de semana vienen sombreados para ubicarse más rápido.",
        "La hoja LOG_RESERVAS es el listado plano: ahí escribe el CRM al sincronizar.",
        "No cambiar los títulos de LOG_RESERVAS ni el orden de las columnas.",
    ]:
        ws.merge_cells(start_row=f, start_column=1, end_row=f, end_column=3)
        c = ws.cell(row=f, column=1, value=f"•  {texto}")
        c.font = Font(size=10)
        c.alignment = IZQ
        f += 1

    f += 1
    titulo(f, "TARIFAS POR DEPARTAMENTO, POR NOCHE"); f += 1
    linea(f, "Complejo / tipología", "Neto", "Final con IVA (lo que se cobra)"); f += 1
    tarifas = [
        ("El Descanso · Monoambiente", 140000),
        ("El Descanso · 2 dormitorios", 160000),
        ("Carmela · 1 dormitorio", 180000),
        ("Carmela · 2 dormitorios", 220000),
        ("Centro de Playa · Monoambiente", 160000),
        ("Centro de Playa · 1 dormitorio", 160000),
    ]
    for nombre, neto in tarifas:
        ws.cell(row=f, column=1, value=nombre).font = Font(size=10)
        c = ws.cell(row=f, column=2, value=neto)
        c.number_format = '"$"#,##0'
        c.alignment = Alignment(horizontal="right")
        c = ws.cell(row=f, column=3, value=round(neto * 1.21))
        c.number_format = '"$"#,##0'
        c.font = Font(bold=True, size=10)
        c.alignment = Alignment(horizontal="right")
        f += 1
    ws.cell(row=f, column=1,
            value="Tarifas en pesos, por departamento por noche, IVA incluido. "
                  "Solo alojamiento. Nunca se cobra por persona.").font = Font(size=9, italic=True)
    ws.merge_cells(start_row=f, start_column=1, end_row=f, end_column=3)
    f += 2

    titulo(f, "ESTADOS"); f += 1
    estados = [
        ("Reservada con seña", "3F9960"),
        ("Reservada sin seña (pendiente de pago)", "E8A13C"),
        ("Bloqueada", "8A8A8A"),
        ("Ocupación interna", "6B5A8A"),
        ("Mantenimiento", "8A6F4D"),
    ]
    for nombre, color in estados:
        c = ws.cell(row=f, column=1, value=nombre)
        c.font = Font(size=10)
        ws.cell(row=f, column=2).fill = PatternFill("solid", start_color=color)
        ws.cell(row=f, column=2).border = BORDE
        f += 1

    f += 1
    titulo(f, "INVENTARIO"); f += 1
    linea(f, "Unidad", "Pax", "Camas"); f += 1
    complejo_actual = None
    for complejo, unidad, tipologia, camas, pax, vendible in filas:
        if complejo != complejo_actual:
            complejo_actual = complejo
            c = ws.cell(row=f, column=1, value=complejo.upper())
            c.font = Font(bold=True, size=10, color=GOLD)
            f += 1
        ws.cell(row=f, column=1, value=f"   {unidad}" + ("" if vendible else "  (uso interno)"))
        ws.cell(row=f, column=1).font = Font(size=10)
        ws.cell(row=f, column=2, value=pax or "—").alignment = Alignment(horizontal="center")
        ws.cell(row=f, column=3, value=camas or "—").font = Font(size=10)
        f += 1

    return ws


def main():
    filas = unidades_publicadas()
    wb = Workbook()
    wb.remove(wb.active)  # saca la hoja vacía por defecto

    anio, mes = PRIMER_MES
    for _ in range(CANT_MESES):
        hoja_mes(wb, anio, mes, filas)
        mes += 1
        if mes > 12:
            mes, anio = 1, anio + 1

    hoja_log(wb)
    hoja_referencias(wb, filas)
    wb.active = 0

    wb.save(SALIDA)
    vendibles = sum(1 for f in filas if f[5])
    print(f"Planilla generada: {SALIDA}")
    print(f"  {len(filas)} unidades ({vendibles} vendibles) · "
          f"{CANT_MESES} meses · hojas: {len(wb.sheetnames)}")


if __name__ == "__main__":
    main()
