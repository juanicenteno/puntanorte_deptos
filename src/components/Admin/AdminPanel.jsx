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

// Íconos de línea fina (trazo 1.3, sin relleno): el peso visual lo da la
// tipografía, no el ícono. Reemplazan a los emojis, que rompían la paleta.
const ICONOS = {
  hoy: "M3.5 10.5 12 3.5l8.5 7M5.5 9.5v10h13v-10M9.75 19.5v-5.75h4.5v5.75",
  plano: "M4 6.5h16v13H4zM4 10.5h16M8.5 3.5v4M15.5 3.5v4M8 14h2M14 14h2",
  reservas: "M10.75 17a6.25 6.25 0 1 0 0-12.5 6.25 6.25 0 0 0 0 12.5ZM15.5 15.5 20 20",
  empresas: "M4.5 20.5v-16h9v16M13.5 20.5h6v-11h-6M7.5 8h2.5M7.5 12h2.5M7.5 16h2.5M16 13h1M16 17h1",
  usuarios:
    "M9 11.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM2.5 20c0-3.3 2.9-5.5 6.5-5.5s6.5 2.2 6.5 5.5M16 5.2a3.5 3.5 0 0 1 0 6.6M17.5 14.9c2.5.6 4 2.5 4 5.1",
};

function Icono({ nombre }) {
  return (
    <svg className="tab_icono" viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden="true">
      <path d={ICONOS[nombre]} strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

// [id, etiqueta, rol requerido (opcional)]
const TABS = [
  ["hoy", "Hoy"],
  ["plano", "Plano"],
  ["reservas", "Reservas"],
  ["empresas", "Empresas"],
  ["usuarios", "Usuarios", "admin"],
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
            <button
              key={id}
              className={tab === id ? "activo" : ""}
              onClick={() => setTab(id)}
              aria-current={tab === id ? "page" : undefined}
            >
              <Icono nombre={id} />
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
