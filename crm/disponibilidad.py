# -*- coding: utf-8 -*-
"""
Plano de ocupación simplificado para imprimir a PDF (Ctrl+P > Guardar como
PDF), igual que el voucher y el informe: no suma dependencias al VPS.

Para cada día del rango (ambos incluidos) y cada complejo dice cuántas
unidades están ocupadas y cuáles quedan libres, agrupadas por tipo:

    Martes 15 de diciembre
    Carmela       4 ocupadas de 6    Libres: 1 dormitorio: Depa 01, Depa 03
                                             2 dormitorios: Depa 06

"Ocupada" un día = esa noche tiene reserva, bloqueo, ocupación interna o
mantenimiento (el día de salida ya cuenta como libre). Solo cuenta unidades
vendibles de complejos publicados.
"""

import datetime as dt
import html

from voucher import fecha_larga

MAX_DIAS = 62  # dos meses: más que eso ya es el Excel


def datos(con, desde, hasta):
    """desde/hasta: fechas ISO, ambas incluidas.
    Devuelve [{fecha, complejos: [{complejo, total, ocupadas, libres: [(tipo, [unidades])]}]}]"""
    d1, d2 = dt.date.fromisoformat(desde), dt.date.fromisoformat(hasta)
    unidades = con.execute(
        """SELECT d.id, d.nombre, d.tipologia, c.id AS cid, c.nombre AS complejo
           FROM departamentos d JOIN complejos c ON c.id = d.complejo_id
           WHERE c.publicado = 1 AND d.activo = 1 AND d.vendible = 1
           ORDER BY c.id, d.id"""
    ).fetchall()
    # noches ocupadas por unidad dentro del rango, con una sola consulta
    ocupadas = {}
    for r in con.execute(
        """SELECT depto_id, llegada, salida FROM reservas
           WHERE estado != 'cancelada' AND llegada <= ? AND salida > ?""",
        (d2.isoformat(), d1.isoformat()),
    ):
        noche = max(dt.date.fromisoformat(r["llegada"]), d1)
        fin = min(dt.date.fromisoformat(r["salida"]), d2 + dt.timedelta(days=1))
        while noche < fin:
            ocupadas.setdefault(r["depto_id"], set()).add(noche)
            noche += dt.timedelta(days=1)

    dias = []
    dia = d1
    while dia <= d2:
        complejos = {}
        for u in unidades:
            c = complejos.setdefault(u["cid"], {"complejo": u["complejo"], "total": 0,
                                                "ocupadas": 0, "libres": {}})
            c["total"] += 1
            if dia in ocupadas.get(u["id"], ()):
                c["ocupadas"] += 1
            else:
                c["libres"].setdefault(u["tipologia"] or "Sin tipo", []).append(u["nombre"])
        for c in complejos.values():
            c["libres"] = list(c["libres"].items())
        dias.append({"fecha": dia, "complejos": list(complejos.values())})
        dia += dt.timedelta(days=1)
    return dias


def _e(v):
    return html.escape(str(v))


ESTILOS = """
@page { size: A4 portrait; margin: 14mm; }
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: 'Jost','Segoe UI',Arial,sans-serif; color: #14242e; background: #f1efea;
  padding: 24px; }
.hoja { max-width: 760px; margin: 0 auto; background: #fff; padding: 34px 40px;
  box-shadow: 0 6px 30px rgba(0,0,0,.12); }
.cab { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px;
  border-bottom: 2px solid #b08d57; padding-bottom: 14px; margin-bottom: 8px; }
.cab img { height: 42px; }
.cab .periodo { text-align: right; font-size: 12px; color: #6b6459; line-height: 1.5; }
h1 { font-family: 'Cormorant Garamond',Georgia,serif; font-size: 26px; font-weight: 600;
  margin: 18px 0 4px; }
.dia { break-inside: avoid; margin-top: 22px; }
h2 { font-family: 'Cormorant Garamond',Georgia,serif; font-size: 19px; font-weight: 600;
  padding-bottom: 6px; border-bottom: 1px solid #e7e1d6; }
h2 small { font-family: 'Jost','Segoe UI',Arial,sans-serif; font-size: 11px; font-weight: 400;
  color: #8a8378; margin-left: 8px; }
table { width: 100%; border-collapse: collapse; }
td { padding: 9px 4px; border-bottom: 1px solid #f0ece2; font-size: 13px; vertical-align: top; }
td.complejo { width: 130px; font-weight: 600; }
td.ocup { width: 130px; white-space: nowrap; }
td.ocup b { font-size: 15px; }
td.ocup small { color: #8a8378; }
.tipo { color: #8a8378; font-size: 11px; letter-spacing: .04em; }
.libres div + div { margin-top: 3px; }
.lleno { color: #b5473a; font-weight: 600; }
.barra { max-width: 760px; margin: 0 auto 12px; }
.barra button { font: inherit; font-size: 13px; padding: 9px 18px; cursor: pointer;
  border: 1px solid #14242e; background: #14242e; color: #fff; border-radius: 4px; }
@media print { body { background: #fff; padding: 0 } .hoja { box-shadow: none; padding: 0; max-width: none }
  .barra { display: none } }
"""


def _fila(c):
    if c["libres"]:
        libres = "".join(
            f"<div><span class='tipo'>{_e(tipo)}:</span> {_e(', '.join(nombres))}</div>"
            for tipo, nombres in c["libres"]
        )
    else:
        libres = "<span class='lleno'>Completo</span>"
    return (f"<tr><td class='complejo'>{_e(c['complejo'])}</td>"
            f"<td class='ocup'><b>{c['ocupadas']}</b> <small>ocupadas de {c['total']}</small></td>"
            f"<td class='libres'>{libres}</td></tr>")


def html_ocupacion(desde, hasta, dias):
    if desde == hasta:
        periodo = fecha_larga(desde).capitalize()
    else:
        periodo = f"Del {fecha_larga(desde)}<br>al {fecha_larga(hasta)}"

    bloques = ""
    for d in dias:
        libres = sum(len(n) for c in d["complejos"] for _, n in c["libres"])
        total = sum(c["total"] for c in d["complejos"])
        bloques += (
            f"<div class='dia'><h2>{_e(fecha_larga(d['fecha'].isoformat()).capitalize())}"
            f"<small>{libres} libres de {total}</small></h2>"
            f"<table>{''.join(_fila(c) for c in d['complejos'])}</table></div>"
        )

    return f"""<!doctype html><html lang="es-AR"><head><meta charset="utf-8">
<title>Ocupación {desde}{'' if desde == hasta else ' a ' + hasta}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@600&family=Jost:wght@300;400;600&display=swap" rel="stylesheet">
<style>{ESTILOS}</style></head><body>
<div class="barra"><button onclick="window.print()">Descargar PDF / Imprimir</button></div>
<div class="hoja">
  <div class="cab">
    <img src="/img/logo.webp" alt="Punta Norte Deptos">
    <div class="periodo">{periodo}</div>
  </div>
  <h1>Ocupación</h1>
  {bloques}
</div>
</body></html>"""
