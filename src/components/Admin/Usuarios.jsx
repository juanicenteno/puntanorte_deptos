import { useEffect, useState } from "react";
import { api, fecha } from "./api.js";

const VACIO = { usuario: "", nombre: "", clave: "", rol: "operador" };

/** Sugiere una clave provisoria legible, fácil de dictar por teléfono. */
function claveSugerida() {
  const palabras = ["Playa", "Doradas", "Carmela", "Descanso", "Atlantico", "Patagonia"];
  const p = palabras[Math.floor(Math.random() * palabras.length)];
  return `${p}${Math.floor(1000 + Math.random() * 9000)}`;
}

export default function Usuarios({ version, yo }) {
  const [lista, setLista] = useState([]);
  const [nuevo, setNuevo] = useState(null);
  const [editando, setEditando] = useState(null);
  const [clave, setClave] = useState(null); // { id, nombre, valor }
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");

  const cargar = () => api("/usuarios").then(setLista).catch((e) => setError(e.message));
  useEffect(() => {
    cargar();
  }, [version]);

  const guardarNuevo = async (e) => {
    e.preventDefault();
    setError("");
    try {
      await api("/usuarios", { method: "POST", body: JSON.stringify(nuevo) });
      setAviso(`Usuario «${nuevo.usuario}» creado. Clave provisoria: ${nuevo.clave}`);
      setNuevo(null);
      cargar();
    } catch (err) {
      setError(err.message);
    }
  };

  const guardarEdicion = async (e) => {
    e.preventDefault();
    setError("");
    try {
      await api(`/usuarios/${editando.id}`, {
        method: "PUT",
        body: JSON.stringify({
          nombre: editando.nombre,
          rol: editando.rol,
          activo: !!editando.activo,
        }),
      });
      setEditando(null);
      setAviso("Usuario actualizado.");
      cargar();
    } catch (err) {
      setError(err.message);
    }
  };

  const guardarClave = async (e) => {
    e.preventDefault();
    setError("");
    try {
      await api(`/usuarios/${clave.id}/clave`, {
        method: "POST",
        body: JSON.stringify({ clave: clave.valor }),
      });
      setAviso(`Clave de ${clave.nombre} cambiada a: ${clave.valor} — avisale que la cambie al entrar.`);
      setClave(null);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="caja">
      <div className="filtros">
        <h3>Usuarios del panel</h3>
        <span className="espacio" />
        <button className="primario" onClick={() => setNuevo({ ...VACIO, clave: claveSugerida() })}>
          + Nuevo usuario
        </button>
      </div>

      {aviso && <p className="aviso_ok">{aviso}</p>}
      {error && !nuevo && !editando && !clave && <p className="error">{error}</p>}

      <table>
        <thead>
          <tr>
            <th>Usuario</th><th>Nombre</th><th>Rol</th><th>Estado</th><th>Creado</th><th></th>
          </tr>
        </thead>
        <tbody>
          {lista.map((x) => (
            <tr key={x.id} className={x.activo ? "" : "tachada"}>
              <td><b>{x.usuario}</b>{x.usuario === yo?.usuario && <span className="gris"> (vos)</span>}</td>
              <td>{x.nombre}</td>
              <td>
                <span className="chip" style={{ background: x.rol === "admin" ? "#14242e" : "#8a8a8a" }}>
                  {x.rol}
                </span>
              </td>
              <td>{x.activo ? "Activo" : "Inactivo"}</td>
              <td>{fecha(x.creado)}</td>
              <td className="acciones_celda">
                <button onClick={() => setEditando({ ...x })}>Editar</button>
                <button onClick={() => setClave({ id: x.id, nombre: x.nombre, valor: claveSugerida() })}>
                  Cambiar clave
                </button>
              </td>
            </tr>
          ))}
          {lista.length === 0 && (
            <tr><td colSpan="6" className="gris">No hay usuarios cargados.</td></tr>
          )}
        </tbody>
      </table>

      {/* ── alta ─────────────────────────────────────────────── */}
      {nuevo && (
        <div className="modal_fondo" onClick={(e) => e.target === e.currentTarget && setNuevo(null)}>
          <form className="modal" onSubmit={guardarNuevo}>
            <header>
              <h2>Nuevo usuario</h2>
              <button type="button" className="cerrar" onClick={() => setNuevo(null)}>✕</button>
            </header>
            <div className="fila">
              <label>
                Usuario (para entrar) *
                <input value={nuevo.usuario} required minLength="3"
                       onChange={(e) => setNuevo({ ...nuevo, usuario: e.target.value.toLowerCase() })} />
              </label>
              <label>
                Nombre *
                <input value={nuevo.nombre} required
                       onChange={(e) => setNuevo({ ...nuevo, nombre: e.target.value })} />
              </label>
            </div>
            <div className="fila">
              <label>
                Clave provisoria *
                <input value={nuevo.clave} required minLength="6"
                       onChange={(e) => setNuevo({ ...nuevo, clave: e.target.value })} />
              </label>
              <label className="corto">
                Rol
                <select value={nuevo.rol} onChange={(e) => setNuevo({ ...nuevo, rol: e.target.value })}>
                  <option value="operador">Operador</option>
                  <option value="admin">Administrador</option>
                </select>
              </label>
            </div>
            <p className="gris chico">
              El administrador ve el historial y puede gestionar usuarios y borrar pagos.
              Pasale la clave y pedile que la cambie al entrar.
            </p>
            {error && <p className="error">{error}</p>}
            <footer>
              <span className="espacio" />
              <button type="button" onClick={() => setNuevo(null)}>Cerrar</button>
              <button type="submit" className="primario">Crear</button>
            </footer>
          </form>
        </div>
      )}

      {/* ── edición ──────────────────────────────────────────── */}
      {editando && (
        <div className="modal_fondo" onClick={(e) => e.target === e.currentTarget && setEditando(null)}>
          <form className="modal" onSubmit={guardarEdicion}>
            <header>
              <h2>{editando.usuario}</h2>
              <button type="button" className="cerrar" onClick={() => setEditando(null)}>✕</button>
            </header>
            <div className="fila">
              <label>
                Nombre *
                <input value={editando.nombre} required
                       onChange={(e) => setEditando({ ...editando, nombre: e.target.value })} />
              </label>
              <label className="corto">
                Rol
                <select value={editando.rol}
                        onChange={(e) => setEditando({ ...editando, rol: e.target.value })}>
                  <option value="operador">Operador</option>
                  <option value="admin">Administrador</option>
                </select>
              </label>
            </div>
            <label className="radio">
              <input type="checkbox" checked={!!editando.activo}
                     onChange={(e) => setEditando({ ...editando, activo: e.target.checked })} />
              Activo (si lo desactivás no puede entrar y se le cierran las sesiones)
            </label>
            {error && <p className="error">{error}</p>}
            <footer>
              <span className="espacio" />
              <button type="button" onClick={() => setEditando(null)}>Cerrar</button>
              <button type="submit" className="primario">Guardar</button>
            </footer>
          </form>
        </div>
      )}

      {/* ── cambio de clave ──────────────────────────────────── */}
      {clave && (
        <div className="modal_fondo" onClick={(e) => e.target === e.currentTarget && setClave(null)}>
          <form className="modal" onSubmit={guardarClave}>
            <header>
              <h2>Clave de {clave.nombre}</h2>
              <button type="button" className="cerrar" onClick={() => setClave(null)}>✕</button>
            </header>
            <label>
              Clave nueva *
              <input value={clave.valor} required minLength="6"
                     onChange={(e) => setClave({ ...clave, valor: e.target.value })} />
            </label>
            <p className="gris chico">
              Se le cierran todas las sesiones abiertas. Pasale esta clave y pedile que la
              cambie al entrar.
            </p>
            {error && <p className="error">{error}</p>}
            <footer>
              <span className="espacio" />
              <button type="button" onClick={() => setClave(null)}>Cerrar</button>
              <button type="submit" className="primario">Cambiar clave</button>
            </footer>
          </form>
        </div>
      )}
    </div>
  );
}
