import { useEffect, useState } from "react";
import { agrupar, api, fecha, iso, plata, textoDeptos } from "./api.js";

function Lista({ titulo, lista, vacio, abrirReserva, tono }) {
  const filas = agrupar(lista);
  return (
    <div className={`caja${tono ? " caja_" + tono : ""}`}>
      <h3>{titulo} <span className="contador">{lista.length}</span></h3>
      {filas.length === 0 ? (
        <p className="gris">{vacio}</p>
      ) : (
        <ul className="lista">
          {filas.map((r) => (
            <li key={r.grupo_id || r.id} onClick={() => abrirReserva(r.unidades?.[0] || r)}>
              <b>{r.huesped}</b>
              <span>
                {textoDeptos(r)}
                {r.unidades.length > 1 ? ` (${r.deptos.join(", ")})` : ""}
                {r.empresa ? ` · ${r.empresa}` : ""}
              </span>
              <span className="gris">
                #{r.id} · {fecha(r.llegada)} al {fecha(r.salida)}
                {r.saldo > 0 && <b className="rojo"> · debe {plata(r.saldo, r.moneda)}</b>}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function Hoy({ version, abrirReserva }) {
  const [d, setD] = useState(null);
  // PDF de ocupación día por día (ambas fechas incluidas): por defecto, hoy
  const [dispoDesde, setDispoDesde] = useState(() => iso(new Date()));
  const [dispoHasta, setDispoHasta] = useState(() => iso(new Date()));
  useEffect(() => {
    api("/hoy").then(setD).catch(() => {});
  }, [version]);
  if (!d) return <p className="cargando">Cargando...</p>;

  const alertas =
    d.alertas.senas_vencidas.length + d.alertas.llegan_sin_sena.length + d.alertas.sin_facturar.length;

  return (
    <>
      <div className="tarjetas">
        {d.ocupacion.map((c) => (
          <div key={c.id} className="tarjeta">
            <strong>{c.ocupados}/{c.total}</strong>
            <span>{c.nombre}</span>
            <small>{c.ubicacion}</small>
          </div>
        ))}
        <div className={`tarjeta ${alertas ? "alerta" : ""}`}>
          <strong>{alertas}</strong>
          <span>Alertas</span>
        </div>
      </div>

      <div className="filtros">
        <span>Ocupación del</span>
        <input type="date" value={dispoDesde}
               onChange={(e) => {
                 setDispoDesde(e.target.value);
                 // que el rango no quede al revés al mover la primera fecha
                 if (e.target.value > dispoHasta) setDispoHasta(e.target.value);
               }} />
        <span>al</span>
        <input type="date" value={dispoHasta} onChange={(e) => setDispoHasta(e.target.value)} />
        <a
          className={`boton_enlace ${dispoHasta >= dispoDesde ? "" : "inactivo"}`}
          href={`/api/admin/export/disponibilidad?desde=${dispoDesde}&hasta=${dispoHasta}`}
          target="_blank"
          rel="noopener"
          title="Día por día: cuántas ocupadas hay en cada complejo y cuáles quedan libres"
        >
          PDF ocupación
        </a>
      </div>

      <div className="columnas">
        <Lista titulo="Llegadas hoy" lista={d.llegadas} vacio="Nadie llega hoy." abrirReserva={abrirReserva} />
        <Lista titulo="Salidas hoy" lista={d.salidas} vacio="Nadie se va hoy." abrirReserva={abrirReserva} />
        <Lista titulo="En casa" lista={d.en_casa} vacio="No hay huéspedes alojados." abrirReserva={abrirReserva} />
        <Lista titulo="Llegadas mañana" lista={d.llegadas_manana} vacio="Nadie llega mañana." abrirReserva={abrirReserva} />
      </div>

      {alertas > 0 && (
        <div className="columnas">
          {d.alertas.senas_vencidas.length > 0 && (
            <Lista titulo="Señas vencidas" tono="alerta" lista={d.alertas.senas_vencidas}
                   vacio="" abrirReserva={abrirReserva} />
          )}
          {d.alertas.llegan_sin_sena.length > 0 && (
            <Lista titulo="Llegan en 7 días sin seña" tono="aviso" lista={d.alertas.llegan_sin_sena}
                   vacio="" abrirReserva={abrirReserva} />
          )}
          {d.alertas.sin_facturar.length > 0 && (
            <Lista titulo="Finalizadas sin facturar" tono="aviso" lista={d.alertas.sin_facturar}
                   vacio="" abrirReserva={abrirReserva} />
          )}
        </div>
      )}
    </>
  );
}
