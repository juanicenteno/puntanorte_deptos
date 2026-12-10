import { useEffect, useMemo, useState } from "react";
import { agrupar, api, fecha, iso, plata, textoCancelada, textoDeptos, ESTADOS, TIPOS_OCUPACION } from "./api.js";
import Exportar from "./Exportar.jsx";

export default function Reservas({ version, complejos, abrirReserva }) {
  const [filtros, setFiltros] = useState(() => {
    const hoy = new Date();
    const fin = new Date(hoy.getTime());
    fin.setMonth(fin.getMonth() + 3);
    return {
      q: "",
      estado: "",
      complejo_id: "",
      canceladas: 0,
      desde: iso(hoy),
      hasta: iso(fin),
    };
  });
  const [lista, setLista] = useState([]);

  useEffect(() => {
    const p = new URLSearchParams();
    if (filtros.q) p.set("q", filtros.q);
    if (filtros.estado) p.set("estado", filtros.estado);
    if (filtros.complejo_id) p.set("complejo_id", filtros.complejo_id);
    if (filtros.canceladas) p.set("canceladas", "1");
    if (filtros.desde) p.set("desde", filtros.desde);
    if (filtros.hasta) p.set("hasta", filtros.hasta);
    const t = setTimeout(() => {
      api(`/reservas?${p}`).then(setLista).catch(() => {});
    }, 250);
    return () => clearTimeout(t);
  }, [filtros, version]);

  const filas = useMemo(() => agrupar(lista), [lista]);

  return (
    <div className="caja">
      <div className="filtros">
        <input
          placeholder="Buscar huésped, empresa o n°..."
          value={filtros.q}
          onChange={(e) => setFiltros({ ...filtros, q: e.target.value })}
        />
        <select value={filtros.complejo_id} onChange={(e) => setFiltros({ ...filtros, complejo_id: e.target.value })}>
          <option value="">Todos los complejos</option>
          {complejos.map((c) => (
            <option key={c.id} value={c.id}>{c.nombre}</option>
          ))}
        </select>
        <select value={filtros.estado} onChange={(e) => setFiltros({ ...filtros, estado: e.target.value })}>
          <option value="">Todos los estados</option>
          <option value="sin_sena">Sin seña</option>
          <option value="con_sena">Con seña</option>
        </select>
        <label className="rango">
          Desde
          <input type="date" value={filtros.desde}
                 onChange={(e) => setFiltros({ ...filtros, desde: e.target.value })} />
        </label>
        <label className="rango">
          Hasta
          <input type="date" value={filtros.hasta}
                 onChange={(e) => setFiltros({ ...filtros, hasta: e.target.value })} />
        </label>
        <label className="check">
          <input type="checkbox" checked={!!filtros.canceladas}
                 onChange={(e) => setFiltros({ ...filtros, canceladas: e.target.checked ? 1 : 0 })} />
          Ver canceladas
        </label>
        <span className="espacio" />
        <Exportar
          desde={filtros.desde}
          hasta={filtros.hasta}
          canceladas={!!filtros.canceladas}
          complejoId={Number(filtros.complejo_id) || 0}
        />
        <button className="primario" onClick={() => abrirReserva({})}>+ Nueva reserva</button>
      </div>

      <table>
        <thead>
          <tr>
            <th>#</th><th>Huésped</th><th>Empresa</th><th>Depto</th>
            <th>Llegada</th><th>Salida</th><th>Estado</th><th>Total</th><th>Saldo</th>
            <th>Origen</th><th>Cargó</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((r) => (
            <tr key={r.grupo_id || r.id} onClick={() => abrirReserva(r.unidades?.[0] || r)}
                className={r.estado === "cancelada" ? "tachada" : ""}>
              <td>{r.id}</td>
              <td>
                {TIPOS_OCUPACION[r.tipo]
                  ? <i>{r.notas || TIPOS_OCUPACION[r.tipo].nombre}</i>
                  : r.huesped}
              </td>
              <td>{r.empresa || "—"}</td>
              <td title={r.deptos.join(", ")}>{textoDeptos(r)}</td>
              <td>{fecha(r.llegada)}</td>
              <td>{fecha(r.salida)}</td>
              <td>
                <span
                  className="chip"
                  style={{
                    background:
                      TIPOS_OCUPACION[r.tipo]?.color || ESTADOS[r.estado]?.color,
                  }}
                >
                  {r.estado === "cancelada"
                    ? textoCancelada(r.cancel_motivo)
                    : TIPOS_OCUPACION[r.tipo]?.nombre || ESTADOS[r.estado]?.nombre}
                </span>
              </td>
              <td>{TIPOS_OCUPACION[r.tipo] ? "—" : plata(r.tarifa_total, r.moneda)}</td>
              <td className={r.saldo > 0 ? "rojo" : "verde"}>
                {TIPOS_OCUPACION[r.tipo] ? "—" : plata(r.saldo, r.moneda)}
              </td>
              <td>{r.origen || "—"}</td>
              <td className="gris">{r.creado_por || "—"}</td>
            </tr>
          ))}
          {filas.length === 0 && (
            <tr><td colSpan="11" className="gris">No hay reservas con esos filtros.</td></tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
