import { useEffect, useMemo, useState } from "react";
import { api, iso, ESTADOS, TIPOS_OCUPACION } from "./api.js";
import Exportar from "./Exportar.jsx";

const DIA_MS = 86400000;
const DIAS_POR_DEFECTO = 31;
const MAX_DIAS = 120;  // más que esto se vuelve ilegible y pesado
const DIAS = ["D", "L", "M", "M", "J", "V", "S"];
const MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];

/** Rango por defecto: desde anteayer, un mes para adelante. */
function rangoInicial() {
  const d = new Date();
  d.setDate(d.getDate() - 2);
  d.setHours(12, 0, 0, 0);
  const f = new Date(d.getTime() + (DIAS_POR_DEFECTO - 1) * DIA_MS);
  return { desde: iso(d), hasta: iso(f) };
}

export default function Plano({ version, abrirReserva }) {
  const [rango, setRango] = useState(rangoInicial);
  const [datos, setDatos] = useState(null);
  // reserva bajo el mouse: se resaltan todas sus unidades en el plano
  const [grupoResaltado, setGrupoResaltado] = useState(null);

  // el rango es inclusivo en los dos extremos; si está al revés o es
  // demasiado largo se acomoda solo en vez de romper
  const dias = useMemo(() => {
    const d1 = new Date(rango.desde + "T12:00:00");
    const d2 = new Date(rango.hasta + "T12:00:00");
    if (isNaN(d1) || isNaN(d2)) return [];
    const total = Math.min(Math.max(Math.round((d2 - d1) / DIA_MS) + 1, 1), MAX_DIAS);
    return Array.from({ length: total }, (_, i) => new Date(d1.getTime() + i * DIA_MS));
  }, [rango]);

  const desde = dias.length ? iso(dias[0]) : rango.desde;
  const hasta = dias.length ? iso(new Date(dias[dias.length - 1].getTime() + DIA_MS)) : rango.hasta;

  useEffect(() => {
    if (!dias.length) return;
    api(`/plano?desde=${desde}&hasta=${hasta}`).then(setDatos).catch(() => {});
  }, [desde, hasta, version]);

  const mover = (n) => {
    const d1 = new Date(rango.desde + "T12:00:00");
    const d2 = new Date(rango.hasta + "T12:00:00");
    setRango({
      desde: iso(new Date(d1.getTime() + n * DIA_MS)),
      hasta: iso(new Date(d2.getTime() + n * DIA_MS)),
    });
  };

  if (!datos) return <p className="cargando">Cargando plano...</p>;

  const hoy = iso(new Date());
  const recortado = dias.length === MAX_DIAS;

  // cuántas unidades tiene cada reserva (para el tooltip)
  const porGrupo = {};
  for (const r of datos.reservas) {
    if (r.grupo_id) (porGrupo[r.grupo_id] ||= []).push(r);
  }

  const indice = (fechaIso) =>
    Math.round((new Date(fechaIso + "T12:00:00") - dias[0]) / DIA_MS);

  return (
    <div className="plano">
      <div className="plano_nav">
        <label className="rango">
          Desde
          <input
            type="date"
            value={rango.desde}
            onChange={(e) => setRango({ ...rango, desde: e.target.value })}
          />
        </label>
        <label className="rango">
          Hasta
          <input
            type="date"
            value={rango.hasta}
            onChange={(e) => setRango({ ...rango, hasta: e.target.value })}
          />
        </label>
        <button onClick={() => mover(-14)}>« 2 sem</button>
        <button onClick={() => mover(-7)}>‹ 1 sem</button>
        <button onClick={() => setRango(rangoInicial())}>Hoy</button>
        <button onClick={() => mover(7)}>1 sem ›</button>
        <button onClick={() => mover(14)}>2 sem »</button>
        <Exportar desde={desde} hasta={hasta} />
        <div className="referencias">
          {Object.entries(ESTADOS).filter(([k]) => k !== "cancelada").map(([k, v]) => (
            <span key={k}><i style={{ background: v.color }} /> {v.nombre}</span>
          ))}
          {Object.entries(TIPOS_OCUPACION).map(([k, v]) => (
            <span key={k}><i style={{ background: v.color }} /> {v.nombre}</span>
          ))}
        </div>
      </div>

      {recortado && (
        <p className="aviso">
          El plano muestra como máximo {MAX_DIAS} días. Acortá el rango para ver
          el resto.
        </p>
      )}

      <div className="plano_scroll">
        <div className="plano_grilla" style={{ "--dias": dias.length }}>
          {/* encabezado de fechas */}
          <div className="celda_nombre encabezado" />
          {dias.map((d, i) => (
            <div key={i} className={`celda_dia encabezado ${[0, 6].includes(d.getDay()) ? "finde" : ""} ${iso(d) === hoy ? "es_hoy" : ""}`}>
              <small>{DIAS[d.getDay()]}</small>
              {d.getDate()}
              {(d.getDate() === 1 || i === 0) && <em>{MESES[d.getMonth()]}</em>}
            </div>
          ))}

          {datos.complejos.map((c) => (
            <Grupo key={c.id} complejo={c} dias={dias} hoy={hoy}
                   reservas={datos.reservas} indice={indice} abrirReserva={abrirReserva}
                   porGrupo={porGrupo} resaltado={grupoResaltado} resaltar={setGrupoResaltado} />
          ))}
        </div>
      </div>
    </div>
  );
}

function Grupo({ complejo, dias, hoy, reservas, indice, abrirReserva, ...resto }) {
  return (
    <>
      <div className="fila_complejo" style={{ gridColumn: `1 / span ${dias.length + 1}` }}>
        {complejo.nombre} · {complejo.ubicacion}
      </div>
      {complejo.deptos.map((d) => {
        const propias = reservas.filter((r) => r.depto_id === d.id);
        return (
          <FilaDepto key={d.id} depto={d} dias={dias} hoy={hoy} reservas={propias}
                     indice={indice} abrirReserva={abrirReserva} {...resto} />
        );
      })}
    </>
  );
}

function FilaDepto({ depto, dias, hoy, reservas, indice, abrirReserva, porGrupo, resaltado, resaltar }) {
  const n = dias.length;
  return (
    <>
      <div className="celda_nombre">{depto.nombre}</div>
      <div className="fila_celdas" style={{ gridColumn: `2 / span ${n}` }}>
        {dias.map((dia, i) => (
          <div
            key={i}
            className={`celda_dia ${[0, 6].includes(dia.getDay()) ? "finde" : ""} ${iso(dia) === hoy ? "es_hoy" : ""}`}
            onClick={() => {
              const llegada = iso(dia);
              const salida = iso(new Date(dia.getTime() + 86400000));
              abrirReserva({ depto_id: depto.id, llegada, salida });
            }}
            title={`${depto.nombre} — ${iso(dia)}: crear reserva`}
          />
        ))}
        {reservas.map((r) => {
          const ini = Math.max(indice(r.llegada), 0);
          const fin = Math.min(indice(r.salida), n);
          if (fin <= 0 || ini >= n) return null;
          const ocup = TIPOS_OCUPACION[r.tipo];
          const color = ocup ? ocup.color : (ESTADOS[r.estado]?.color || "#666");
          const texto = ocup
            ? (r.notas || ocup.nombre)
            : `R${r.numero || r.id} · ${r.huesped}${r.empresa ? ` (${r.empresa})` : ""}`;
          const hermanas = (porGrupo[r.grupo_id] || []).filter((x) => x.id !== r.id);
          const otras = hermanas.length
            ? `\nMisma reserva: ${hermanas.map((x) => `${x.complejo} · ${x.depto}`).join(", ")}`
            : "";
          return (
            <button
              key={r.id}
              type="button"
              className={`barra_reserva ${hermanas.length && resaltado === r.grupo_id ? "resaltada" : ""}`}
              onMouseEnter={() => resaltar(r.grupo_id)}
              onMouseLeave={() => resaltar(null)}
              style={{
                left: `calc(${(ini / n) * 100}% + 2px)`,
                width: `calc(${((fin - ini) / n) * 100}% - 4px)`,
                background: color,
              }}
              title={`${texto} · ${r.llegada} → ${r.salida}${otras}`}
              onClick={(e) => {
                e.stopPropagation();
                abrirReserva(r);
              }}
            >
              {texto}
            </button>
          );
        })}
      </div>
    </>
  );
}
