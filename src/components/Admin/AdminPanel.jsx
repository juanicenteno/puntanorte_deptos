import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import Hoy from "./Hoy.jsx";
import Plano from "./Plano.jsx";
import Reservas from "./Reservas.jsx";
import Empresas from "./Empresas.jsx";
import Usuarios from "./Usuarios.jsx";
import ReservaModal from "./ReservaModal.jsx";
import "./admin.css";

function Login({ alEntrar }) {
  const [usuario, setUsuario] = useState("");
  const [clave, setClave] = useState("");
  const [error, setError] = useState("");
  const [enviando, setEnviando] = useState(false);

  const entrar = async (e) => {
    e.preventDefault();
    setEnviando(true);
    setError("");
    try {
      alEntrar(await api("/login", { method: "POST", body: JSON.stringify({ usuario, clave }) }));
    } catch (err) {
      setError(err.message === "SESION" ? "Usuario o clave incorrectos" : err.message);
    } finally {
      setEnviando(false);
    }
  };

  return (
    <div className="login_fondo">
      <form className="login" onSubmit={entrar}>
        <img src="/img/logo.webp" alt="Punta Norte" />
        <h1>CRM de reservas</h1>
        <label>
          Usuario
          <input value={usuario} onChange={(e) => setUsuario(e.target.value)} autoComplete="username" required />
        </label>
        <label>
          Clave
          <input type="password" value={clave} onChange={(e) => setClave(e.target.value)}
                 autoComplete="current-password" required />
        </label>
        {error && <p className="error">{error}</p>}
        <button className="primario" disabled={enviando}>{enviando ? "Entrando..." : "Entrar"}</button>
      </form>
    </div>
  );
}

// [id, etiqueta, rol requerido (opcional)]
const TABS = [
  ["hoy", "🏠 Hoy"],
  ["plano", "📅 Plano"],
  ["reservas", "🔎 Reservas"],
  ["empresas", "🏢 Empresas"],
  ["usuarios", "👥 Usuarios", "admin"],
];

export default function AdminPanel() {
  const [usuario, setUsuario] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [tab, setTab] = useState("hoy");
  const [version, setVersion] = useState(0); // fuerza recargas tras guardar
  const [modal, setModal] = useState(null); // datos iniciales de ReservaModal
  const [deptos, setDeptos] = useState([]);
  const [empresas, setEmpresas] = useState([]);
  const [complejos, setComplejos] = useState([]);

  useEffect(() => {
    api("/me")
      .then(setUsuario)
      .catch(() => {})
      .finally(() => setCargando(false));
  }, []);

  const cargarCatalogos = useCallback(() => {
    api("/departamentos").then((ds) => {
      setDeptos(ds);
      const cs = [];
      for (const d of ds) {
        if (!cs.find((c) => c.id === d.complejo_id)) cs.push({ id: d.complejo_id, nombre: d.complejo });
      }
      setComplejos(cs);
    }).catch(() => {});
    api("/empresas").then(setEmpresas).catch(() => {});
  }, []);

  useEffect(() => {
    if (usuario) cargarCatalogos();
  }, [usuario, cargarCatalogos]);

  if (cargando) return <p className="cargando">Cargando...</p>;
  if (!usuario) return <Login alEntrar={setUsuario} />;

  const salir = async () => {
    await api("/logout", { method: "POST" });
    setUsuario(null);
  };

  const guardado = () => {
    setModal(null);
    setVersion((v) => v + 1);
  };

  return (
    <div className="panel">
      <header className="barra">
        <img src="/img/logo.webp" alt="Punta Norte" className="barra_logo" />
        <nav>
          {TABS.filter(([, , rol]) => !rol || usuario.rol === rol).map(([id, nombre]) => (
            <button key={id} className={tab === id ? "activo" : ""} onClick={() => setTab(id)}>
              {nombre}
            </button>
          ))}
        </nav>
        <span className="espacio" />
        <span className="quien">{usuario.nombre} ({usuario.rol})</span>
        <button onClick={salir}>Salir</button>
      </header>

      <main>
        {tab === "hoy" && <Hoy version={version} abrirReserva={setModal} />}
        {tab === "plano" && <Plano version={version} abrirReserva={setModal} />}
        {tab === "reservas" && <Reservas version={version} complejos={complejos} abrirReserva={setModal} />}
        {tab === "empresas" && <Empresas version={version} alCambiar={cargarCatalogos} />}
        {tab === "usuarios" && usuario.rol === "admin" && <Usuarios version={version} yo={usuario} />}
      </main>

      {modal && (
        <ReservaModal
          inicial={modal}
          deptos={deptos}
          empresas={empresas}
          alCerrar={() => setModal(null)}
          alGuardar={guardado}
        />
      )}
    </div>
  );
}
