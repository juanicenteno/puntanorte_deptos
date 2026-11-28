import { useEffect, useState } from "react";
import { api, plata } from "./api.js";

const VACIA = { nombre: "", cuit: "", contacto: "", telefono: "", email: "", cond_iva: "", limite_credito: 0, notas: "" };

export default function Empresas({ version, alCambiar }) {
  const [lista, setLista] = useState([]);
  const [editando, setEditando] = useState(null); // objeto empresa o VACIA
  const [error, setError] = useState("");

  const cargar = () => api("/empresas").then(setLista).catch(() => {});
  // el efecto no debe devolver la promesa de cargar(): React la tomaría
  // como función de limpieza y fallaría al desmontar el componente
  useEffect(() => {
    cargar();
  }, [version]);

  const guardar = async (e) => {
    e.preventDefault();
    setError("");
    try {
      const cuerpo = { ...editando, limite_credito: Number(editando.limite_credito) || 0 };
      await api(editando.id ? `/empresas/${editando.id}` : "/empresas", {
        method: editando.id ? "PUT" : "POST",
        body: JSON.stringify(cuerpo),
      });
      setEditando(null);
      cargar();
      alCambiar?.();
    } catch (err) {
      setError(err.message);
    }
  };

  const campo = (k) => (e) => setEditando({ ...editando, [k]: e.target.value });

  return (
    <div className="caja">
      <div className="filtros">
        <h3>Empresas</h3>
        <span className="espacio" />
        <button className="primario" onClick={() => setEditando({ ...VACIA })}>+ Nueva empresa</button>
      </div>

      <table>
        <thead>
          <tr>
            <th>Nombre</th><th>CUIT</th><th>Contacto</th><th>Teléfono</th>
            <th>Reservas</th><th>Saldo pendiente</th><th>Límite</th>
          </tr>
        </thead>
        <tbody>
          {lista.map((e) => (
            <tr key={e.id} onClick={() => setEditando(e)}>
              <td><b>{e.nombre}</b></td>
              <td>{e.cuit || "—"}</td>
              <td>{e.contacto || "—"}</td>
              <td>{e.telefono || "—"}</td>
              <td>{e.reservas}</td>
              <td className={e.saldo > 0 ? "rojo" : "verde"}>{plata(e.saldo || 0)}</td>
              <td>{e.limite_credito ? plata(e.limite_credito) : "—"}</td>
            </tr>
          ))}
          {lista.length === 0 && (
            <tr><td colSpan="7" className="gris">Todavía no hay empresas cargadas.</td></tr>
          )}
        </tbody>
      </table>

      {editando && (
        <div className="modal_fondo" onClick={(e) => e.target === e.currentTarget && setEditando(null)}>
          <form className="modal" onSubmit={guardar}>
            <header>
              <h2>{editando.id ? editando.nombre : "Nueva empresa"}</h2>
              <button type="button" className="cerrar" onClick={() => setEditando(null)}>✕</button>
            </header>
            <div className="fila">
              <label>Razón social / nombre *<input value={editando.nombre} onChange={campo("nombre")} required /></label>
              <label>CUIT<input value={editando.cuit} onChange={campo("cuit")} /></label>
            </div>
            <div className="fila">
              <label>Contacto<input value={editando.contacto} onChange={campo("contacto")} /></label>
              <label>Teléfono<input value={editando.telefono} onChange={campo("telefono")} /></label>
            </div>
            <div className="fila">
              <label>Email<input type="email" value={editando.email} onChange={campo("email")} /></label>
              <label>Condición IVA
                <select value={editando.cond_iva} onChange={campo("cond_iva")}>
                  <option value="">—</option>
                  <option>Responsable Inscripto</option>
                  <option>Monotributo</option>
                  <option>Exento</option>
                  <option>Consumidor Final</option>
                </select>
              </label>
              <label>Límite de crédito (ARS)
                <input type="number" min="0" value={editando.limite_credito} onChange={campo("limite_credito")} />
              </label>
            </div>
            <label>Notas<textarea rows="2" value={editando.notas} onChange={campo("notas")} /></label>
            {error && <p className="error">{error}</p>}
            <footer>
              <span className="espacio" />
              <button type="button" onClick={() => setEditando(null)}>Cerrar</button>
              <button type="submit" className="primario">Guardar</button>
            </footer>
          </form>
        </div>
      )}
    </div>
  );
}
