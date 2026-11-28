import { useEffect, useMemo, useState } from "react";
import { api, iso, ESTADOS, TIPOS_OCUPACION } from "./api.js";

const DIA_MS = 86400000;
const DIAS_VISTA = 31;
const DIAS = ["D", "L", "M", "M", "J", "V", "S"];
const MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];

export default function Plano({ version, abrirReserva }) {
  const [inicio, setInicio] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() - 2);
    d.setHours(12, 0, 0, 0);
    return d;
  });
  const [datos, setDatos] = useState(null);

  const dias = useMemo(
    () => Array.from({ length: DIAS_VISTA }, (_, i) => new Date(inicio.getTime() + i * DIA_MS)),
    [inicio]
  );
  const desde = iso(dias[0]);
  const hasta = iso(new Date(dias[DIAS_VISTA - 1].getTime() + DIA_MS));

  useEffect(() => {
    api(`/plano?desde=${desde}&hasta=${hasta}`).then(setDatos).catch(() => {});
  }, [desde, hasta, version]);

  if (!datos) return <p className="cargando">Cargando plano...</p>;

  const hoy = iso(new Date());
  const mover = (n) => setInicio(new Date(inicio.getTime() + n * DIA_MS));

  const indice = (fechaIso) =>
    Math.round((new Date(fechaIso + "T12:00:00") - dias[0]) / DIA_MS);

  return (
    <div className="plano">
      <div className="plano_nav">
        <button onClick={() => mover(-14)}>« 2 sem</button>
        <button onClick={() => mover(-7)}>‹ 1 sem</button>
        <button onClick={() => { const d = new Date(); d.setDate(d.getDate() - 2); d.setHours(12, 0, 0, 0); setInicio(d); }}>
          Hoy
        </button>
        <button onClick={() => mover(7)}>1 sem ›</button>
        <button onClick={() => mover(14)}>2 sem »</button>
        <div className="referencias">
          {Object.entries(ESTADOS).filter(([k]) => k !== "cancelada").map(([k, v]) => (
            <span key={k}><i style={{ background: v.color }} /> {v.nombre}</span>
          ))}
          {Object.entries(TIPOS_OCUPACION).map(([k, v]) => (
            <span key={k}><i style={{ background: v.color }} /> {v.nombre}</span>
          ))}
        </div>
      </div>

      <div className="plano_scroll">
        <div className="plano_grilla" style={{ "--dias": DIAS_VISTA }}>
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
                   reservas={datos.reservas} indice={indice} abrirReserva={abrirReserva} />
          ))}
        </div>
      </div>
    </div>
  );
}

function Grupo({ complejo, dias, hoy, reservas, indice, abrirReserva }) {
  return (
    <>
      <div className="fila_complejo" style={{ gridColumn: `1 / span ${dias.length + 1}` }}>
        {complejo.nombre} · {complejo.ubicacion}
      </div>
      {complejo.deptos.map((d) => {
        const propias = reservas.filter((r) => r.depto_id === d.id);
        return (
          <FilaDepto key={d.id} depto={d} dias={dias} hoy={hoy} reservas={propias}
                     indice={indice} abrirReserva={abrirReserva} />
        );
      })}
    </>
  );
}

function FilaDepto({ depto, dias, hoy, reservas, indice, abrirReserva }) {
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
            ? `${ocup.icono} ${r.notas || ocup.nombre}`
            : `R${r.id} · ${r.huesped}${r.empresa ? ` (${r.empresa})` : ""}`;
          return (
            <button
              key={r.id}
              type="button"
              className="barra_reserva"
              style={{
                left: `calc(${(ini / n) * 100}% + 2px)`,
                width: `calc(${((fin - ini) / n) * 100}% - 4px)`,
                background: color,
              }}
              title={`${texto} · ${r.llegada} → ${r.salida}`}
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
