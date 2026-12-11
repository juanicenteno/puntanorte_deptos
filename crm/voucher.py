# -*- coding: utf-8 -*-
"""
Voucher de reserva en HTML, pensado para imprimirse a PDF desde el navegador
(Ctrl+P > Guardar como PDF). Se hace así a propósito: no agrega ninguna
dependencia al VPS y el PDF sale igual a lo que se ve en pantalla.

Lo arma `html_voucher(reserva, unidades, pagos)`; lo sirve app.py en
GET /api/admin/voucher/{id}.
"""

import datetime as dt
import html

import db

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def fecha_larga(iso):
    """2026-11-19 -> 'jueves 19 de noviembre de 2026'"""
    try:
        d = dt.date.fromisoformat(str(iso)[:10])
    except (ValueError, TypeError):
        return str(iso or "")
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]} de {d.year}"


def plata(n, moneda="ARS"):
    simbolo = "US$" if moneda == "USD" else "$"
    entero = f"{abs(round(n)):,}".replace(",", ".")
    return f"{simbolo} {'-' if n < 0 else ''}{entero}"


def _e(v):
    """Escapa para HTML; None y 0 se muestran vacíos."""
    return html.escape(str(v)) if v not in (None, "") else ""


ESTILOS = """
@page { size: A4; margin: 14mm; }
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: 'Jost', 'Segoe UI', Arial, sans-serif;
  color: #14242e; font-size: 12px; line-height: 1.5;
  background: #f1efea; padding: 24px;
}
.hoja {
  max-width: 820px; margin: 0 auto; background: #fff;
  padding: 34px 38px; box-shadow: 0 6px 30px rgba(0,0,0,.12);
}
.cabecera { display: flex; justify-content: space-between; align-items: flex-start;
  border-bottom: 2px solid #b08d57; padding-bottom: 16px; margin-bottom: 22px; }
.cabecera img { height: 46px; }
.cabecera .dcha { text-align: right; }
.etiqueta { font-size: 9px; letter-spacing: .18em; text-transform: uppercase; color: #b08d57;
  font-weight: 600; }
.nro { font-family: 'Cormorant Garamond', Georgia, serif; font-size: 26px; font-weight: 600;
  line-height: 1; }
.estado { display: inline-block; margin-top: 6px; font-size: 10px; font-weight: 600;
  letter-spacing: .1em; text-transform: uppercase; color: #fff; background: #3f9960;
  padding: 3px 10px; border-radius: 10px; }
.estado.pend { background: #e8a13c; }
.estado.cancel { background: #b3391f; }
h2 { font-family: 'Cormorant Garamond', Georgia, serif; font-size: 17px; font-weight: 600;
  margin: 22px 0 10px; padding-bottom: 5px; border-bottom: 1px solid #e7e1d6; }
.grilla { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px 20px; }
.dato .k { font-size: 9px; letter-spacing: .12em; text-transform: uppercase; color: #8a8378; }
.dato .v { font-weight: 500; }
table { width: 100%; border-collapse: collapse; margin-top: 4px; }
th { text-align: left; font-size: 9px; letter-spacing: .12em; text-transform: uppercase;
  color: #8a8378; border-bottom: 1px solid #e7e1d6; padding: 6px 8px; font-weight: 600; }
td { padding: 8px; border-bottom: 1px solid #f0ece2; }
td.num, th.num { text-align: right; white-space: nowrap; }
.totales { margin-top: 16px; display: flex; justify-content: flex-end; }
.totales table { width: 300px; }
.totales td { border: none; padding: 4px 8px; }
.totales .total td { border-top: 2px solid #14242e; padding-top: 8px;
  font-size: 15px; font-weight: 700; }
.totales .saldo td { color: #b3391f; font-weight: 700; }
.totales .saldo.ok td { color: #2e7d4f; }
.aviso { background: #faf7f0; border-left: 3px solid #b08d57; padding: 10px 14px;
  margin-top: 8px; font-size: 11px; }
.pie { margin-top: 26px; padding-top: 14px; border-top: 1px solid #e7e1d6;
  display: flex; justify-content: space-between; align-items: flex-end; font-size: 11px;
  color: #6b6459; }
.pie .saludo { font-family: 'Cormorant Garamond', Georgia, serif; font-size: 15px;
  color: #14242e; }
.barra { max-width: 820px; margin: 0 auto 14px; display: flex; gap: 10px; }
.barra button, .barra a { font: inherit; font-size: 12px; padding: 9px 18px; cursor: pointer;
  border: 1px solid #14242e; background: #14242e; color: #fff; border-radius: 4px;
  text-decoration: none; }
.barra a { background: #fff; color: #14242e; }
@media print {
  body { background: #fff; padding: 0; }
  .hoja { box-shadow: none; padding: 0; max-width: none; }
  .barra { display: none; }
}
"""


def html_voucher(r, unidades, pagos, sin_precio=False, consumos=()):
    """r: la reserva (dict). unidades: filas del grupo. pagos: lista de pagos.
    sin_precio: para el huésped o la empresa que no tiene que ver montos;
    saca importes, totales, pagos, consumos y el estado de pago.
    consumos: los extras de la reserva (limpieza, cochera...), suman al total."""
    moneda = r.get("moneda", "ARS")
    total = sum(u["tarifa_total"] for u in unidades) + sum(x["importe"] for x in consumos)
    pagado = sum(p["monto"] for p in pagos)
    saldo = round(total - pagado, 2)
    neto = round(total / (1 + db.IVA))
    impuestos = round(total - neto)

    noches = ""
    try:
        noches = (dt.date.fromisoformat(r["salida"])
                  - dt.date.fromisoformat(r["llegada"])).days
    except Exception:
        pass

    if r.get("estado") == "cancelada":
        clase, texto_estado = "cancel", "Cancelada"
    elif sin_precio:
        # "pendiente de seña" habla de plata: en esta versión no va
        clase, texto_estado = "", "Reservada"
    elif r.get("estado") == "con_sena":
        clase, texto_estado = "", "Confirmada"
    else:
        clase, texto_estado = "pend", "Pendiente de seña"

    huespedes = f"{r.get('adultos') or 0} adulto(s)"
    if r.get("menores"):
        huespedes += f" · {r['menores']} menor(es)"
        if r.get("edades_menores"):
            huespedes += f" ({_e(r['edades_menores'])})"

    filas = ""
    for u in unidades:
        filas += (
            "<tr>"
            f"<td><b>{_e(u['complejo'])}</b> · {_e(u['depto'])}</td>"
            f"<td>{_e(u.get('tipologia'))}</td>"
            f"<td class='num'>{noches}</td>"
            + ("" if sin_precio else f"<td class='num'>{plata(u['tarifa_total'], moneda)}</td>")
            + "</tr>"
        )

    filas_consumos = ""
    for x in ([] if sin_precio else consumos):
        cant = f"{x['cantidad']:g} × {plata(x['precio'], moneda)}" if x["cantidad"] != 1 else ""
        filas_consumos += (
            "<tr>"
            f"<td>{fecha_larga(x['fecha'])}</td>"
            f"<td>{_e(x['concepto'])}</td>"
            f"<td class='num'>{cant}</td>"
            f"<td class='num'>{plata(x['importe'], moneda)}</td>"
            "</tr>"
        )

    filas_pagos = ""
    for p in ([] if sin_precio else pagos):
        filas_pagos += (
            "<tr>"
            f"<td>{fecha_larga(p['fecha'])}</td>"
            f"<td>{_e(p.get('metodo'))}</td>"
            f"<td class='num'>{plata(p['monto'], moneda)}</td>"
            "</tr>"
        )

    def dato(k, v):
        return f"<div class='dato'><div class='k'>{k}</div><div class='v'>{v or '—'}</div></div>"

    n = db.NEGOCIO
    observaciones = " · ".join(
        x for x in [_e(r.get("requerimientos")), _e(r.get("notas"))] if x
    )
    if r.get("mascotas") == "Sí":
        observaciones = ("Viaja con mascota. " + observaciones).strip()

    # fuera del f-string grande: Python 3.11 (el del VPS) no admite
    # f-strings con comillas triples anidados
    th_importe = "" if sin_precio else '<th class="num">Importe</th>'
    totales = "" if sin_precio else f"""<div class="totales">
    <table>
      <tr><td>Subtotal</td><td class="num">{plata(neto, moneda)}</td></tr>
      <tr><td>IVA 21%</td><td class="num">{plata(impuestos, moneda)}</td></tr>
      <tr class="total"><td>Total</td><td class="num">{plata(total, moneda)}</td></tr>
      <tr><td>Pagado</td><td class="num">{plata(pagado, moneda)}</td></tr>
      <tr class="saldo {'ok' if saldo <= 0 else ''}"><td>Saldo a pagar</td><td class="num">{plata(saldo, moneda)}</td></tr>
    </table>
  </div>"""

    return f"""<!doctype html>
<html lang="es-AR"><head>
<meta charset="utf-8">
<title>Voucher #{r['id']} · {_e(r.get('huesped'))} · {n['nombre']}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600&family=Jost:wght@300;400;500;600&display=swap" rel="stylesheet">
<style>{ESTILOS}</style>
</head><body>

<div class="barra">
  <button onclick="window.print()">Descargar PDF / Imprimir</button>
  <a href="?{'' if sin_precio else 'sin_precio=1'}">{'Ver con precios' if sin_precio else 'Ver sin precios'}</a>
  <a href="#" onclick="window.close();return false">Cerrar</a>
</div>

<div class="hoja">
  <div class="cabecera">
    <div>
      <img src="/img/logo.webp" alt="{n['nombre']}">
      <div style="margin-top:6px;font-size:11px;color:#6b6459">{n['direccion']}</div>
    </div>
    <div class="dcha">
      <div class="etiqueta">Voucher de reserva</div>
      <div class="nro">#{r['id']}</div>
      <div class="estado {clase}">{texto_estado}</div>
    </div>
  </div>

  <h2>Datos de la reserva</h2>
  <div class="grilla">
    {dato("Titular", _e(r.get("huesped")))}
    {dato("Empresa", _e(r.get("empresa")))}
    {dato("Huéspedes", huespedes)}
    {dato("Email", _e(r.get("email")))}
    {dato("Teléfono", _e(r.get("telefono")))}
    {dato("Motivo del viaje", _e(r.get("motivo")))}
  </div>

  <h2>Estadía</h2>
  <div class="grilla">
    {dato("Entrada", f"{fecha_larga(r['llegada'])}<br><b>desde las {n['check_in']}</b>")}
    {dato("Salida", f"{fecha_larga(r['salida'])}<br><b>hasta las {n['check_out']}</b>")}
    {dato("Noches", noches)}
  </div>

  <h2>Alojamiento</h2>
  <table>
    <thead><tr><th>Unidad</th><th>Tipología</th><th class="num">Noches</th>{th_importe}</tr></thead>
    <tbody>{filas}</tbody>
  </table>

  {totales}

  {"<h2>Consumos y extras</h2><table><thead><tr><th>Fecha</th><th>Concepto</th><th class='num'>Cantidad</th><th class='num'>Importe</th></tr></thead><tbody>" + filas_consumos + "</tbody></table>" if filas_consumos else ""}
  {"<h2>Pagos recibidos</h2><table><thead><tr><th>Fecha</th><th>Medio</th><th class='num'>Importe</th></tr></thead><tbody>" + filas_pagos + "</tbody></table>" if filas_pagos else ""}

  <h2>Condiciones</h2>
  <div class="aviso">
    {n['cancelacion']}<br>
    {'Solo alojamiento.' if sin_precio else 'Tarifa por departamento y por noche, en pesos argentinos, IVA incluido. Solo alojamiento.'}
  </div>
  {f"<h2>Observaciones</h2><div class='aviso'>{observaciones}</div>" if observaciones else ""}

  <div class="pie">
    <div>
      <b>{n['nombre']}</b><br>
      {n['whatsapp']} · {n['email']}<br>
      {n['web']}
    </div>
    <div class="saludo">¡Buen viaje!</div>
  </div>
</div>

</body></html>"""
