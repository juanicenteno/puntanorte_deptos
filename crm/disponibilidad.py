# -*- coding: utf-8 -*-
"""
Hoja de disponibilidad para imprimir a PDF (Ctrl+P > Guardar como PDF),
igual que el voucher y el informe: no suma dependencias al VPS.

Cuenta, para un rango de noches, las unidades libres de cada complejo y,
dentro de cada uno, por tipo de departamento. "Libre" = sin ninguna
reserva, bloqueo ni ocupación interna en ninguna noche del rango.
Solo cuenta unidades vendibles de complejos publicados.
"""

import datetime as dt
import html

from voucher import fecha_larga


def datos(con, desde, hasta):
    """[{complejo, libres, total, tipos: [{tipologia, libres, total}]}]"""
    filas = con.execute(
        """SELECT c.id AS cid, c.nombre AS complejo, d.tipologia,
                  NOT EXISTS (
                      SELECT 1 FROM reservas r
                      WHERE r.depto_id = d.id AND r.estado != 'cancelada'
                        AND r.llegada < ? AND r.salida > ?) AS libre
           FROM departamentos d JOIN complejos c ON c.id = d.complejo_id
           WHERE c.publicado = 1 AND d.activo = 1 AND d.vendible = 1
           ORDER BY c.id, d.id""",
        (hasta, desde),
    ).fetchall()
    complejos = {}
    for f in filas:
        c = complejos.setdefault(f["cid"], {"complejo": f["complejo"], "libres": 0,
                                            "total": 0, "tipos": {}})
        t = c["tipos"].setdefault(f["tipologia"] or "Sin tipo", {"libres": 0, "total": 0})
        for x in (c, t):
            x["total"] += 1
            x["libres"] += 1 if f["libre"] else 0
    salida = []
    for c in complejos.values():
        c["tipos"] = [{"tipologia": k, **v} for k, v in c["tipos"].items()]
        salida.append(c)
    return salida


def _e(v):
    return html.escape(str(v))


ESTILOS = """
@page { size: A4 portrait; margin: 16mm; }
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: 'Jost','Segoe UI',Arial,sans-serif; color: #14242e; background: #f1efea;
  padding: 24px; }
.hoja { max-width: 720px; margin: 0 auto; background: #fff; padding: 36px 40px;
  box-shadow: 0 6px 30px rgba(0,0,0,.12); }
.cab { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px;
  border-bottom: 2px solid #b08d57; padding-bottom: 14px; margin-bottom: 24px; }
.cab img { height: 42px; }
.cab .fecha { text-align: right; font-size: 12px; color: #6b6459; line-height: 1.5; }
h1 { font-family: 'Cormorant Garamond',Georgia,serif; font-size: 26px; font-weight: 600;
  margin-bottom: 14px; }
h2 { font-family: 'Cormorant Garamond',Georgia,serif; font-size: 19px; font-weight: 600;
  margin: 28px 0 10px; }
table { width: 100%; border-collapse: collapse; }
td { padding: 9px 4px; border-bottom: 1px solid #ece6da; font-size: 14px; }
td.n { text-align: right; font-weight: 600; font-size: 16px; width: 90px; }
td.n small { font-weight: 300; font-size: 11px; color: #8a8378; }
tr.total td { border-top: 2px solid #14242e; border-bottom: 0; font-weight: 600; }
.complejo { font-size: 11px; letter-spacing: .14em; text-transform: uppercase; color: #b08d57;
  padding-top: 16px; border-bottom: 0; }
.cero td.n { color: #b5473a; }
.barra { max-width: 720px; margin: 0 auto 12px; }
.barra button { font: inherit; font-size: 13px; padding: 9px 18px; cursor: pointer;
  border: 1px solid #14242e; background: #14242e; color: #fff; border-radius: 4px; }
@media print { body { background: #fff; padding: 0 } .hoja { box-shadow: none; padding: 0; max-width: none }
  .barra { display: none } }
"""


def _n(libres, total):
    return f"{libres} <small>de {total}</small>"


def html_disponibilidad(desde, hasta, complejos):
    d1, d2 = dt.date.fromisoformat(desde), dt.date.fromisoformat(hasta)
    noches = (d2 - d1).days
    if noches == 1:
        periodo = f"Noche del {fecha_larga(desde)}"
    else:
        periodo = f"Del {fecha_larga(desde)}<br>al {fecha_larga(hasta)} ({noches} noches)"

    generales = "".join(
        f"<tr class='{'cero' if c['libres'] == 0 else ''}'><td>{_e(c['complejo'])}</td>"
        f"<td class='n'>{_n(c['libres'], c['total'])}</td></tr>"
        for c in complejos
    )
    total_l = sum(c["libres"] for c in complejos)
    total_t = sum(c["total"] for c in complejos)
    generales += f"<tr class='total'><td>Total</td><td class='n'>{_n(total_l, total_t)}</td></tr>"

    por_tipo = ""
    for c in complejos:
        por_tipo += f"<tr><td class='complejo' colspan='2'>{_e(c['complejo'])}</td></tr>"
        por_tipo += "".join(
            f"<tr class='{'cero' if t['libres'] == 0 else ''}'><td>{_e(t['tipologia'])}</td>"
            f"<td class='n'>{_n(t['libres'], t['total'])}</td></tr>"
            for t in c["tipos"]
        )

    return f"""<!doctype html><html lang="es-AR"><head><meta charset="utf-8">
<title>Disponibilidad {d1:%d-%m-%Y}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@600&family=Jost:wght@300;400;600&display=swap" rel="stylesheet">
<style>{ESTILOS}</style></head><body>
<div class="barra"><button onclick="window.print()">Descargar PDF / Imprimir</button></div>
<div class="hoja">
  <div class="cab">
    <img src="/img/logo.webp" alt="Punta Norte Deptos">
    <div class="fecha">{periodo}</div>
  </div>
  <h1>Disponibilidad</h1>
  <h2>Habitaciones libres</h2>
  <table>{generales}</table>
  <h2>Por tipo de departamento</h2>
  <table>{por_tipo}</table>
</div>
</body></html>"""
