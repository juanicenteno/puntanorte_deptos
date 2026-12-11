import { useEffect, useMemo, useState } from "react";
import { api, fecha, iso, noches, plata, MOTIVOS_CANCELACION } from "./api.js";

// Una reserva = una cabecera (titular, estado, facturación) + una lista de
// unidades, cada una con su depto (de cualquier complejo), sus fechas, su
// gente y su tarifa. En el backend cada unidad es una fila de `reservas`
// y todas comparten grupo_id.

const IVA = 1.21;

// "Monoambiente · 1 matrimonial + 1 individual · 3 pax": lo que hace falta
// para elegir la unidad correcta sin ir a mirar la planilla
const detalleUnidad = (d) =>
  [d.tipologia, d.camas, d.capacidad ? `${d.capacidad} pax` : ""].filter(Boolean).join(" · ");

const nochesEntre = (a, b) =>
  a && b && b > a ? Math.round((new Date(b + "T12:00:00") - new Date(a + "T12:00:00")) / 86400000) : 0;

// misma cuenta que el backend: (neto + IVA, redondeado) x noches
const tarifaDe = (depto, llegada, salida) =>
  depto ? Math.round((depto.tarifa_neta || 0) * IVA) * nochesEntre(llegada, salida) : 0;

const sumarDias = (isoStr, n) => {
  const d = new Date(isoStr + "T12:00:00");
  d.setDate(d.getDate() + n);
  return iso(d);
};

const seSolapan = (a, b) => a.llegada < b.salida && a.salida > b.llegada;

const ETIQUETA_TIPO = {
  reserva: "Reserva",
  bloqueo: "Bloqueo",
  interna: "Ocupación interna",
  mantenimiento: "Mantenimiento",
};

const CABECERA_VACIA = {
  tipo: "reserva",
  empresa_id: null,
  huesped: "",
  edades_menores: "",
  motivo: "",
  mascotas: "",
  requerimientos: "",
  telefono: "",
  email: "",
  datos_facturacion: "",
  estado: "sin_sena",
  venc_sena: "",
  moneda: "ARS",
  origen: "",
  facturacion: "pendiente",
  nro_factura: "",
  notas: "",
};

// sugerencias para el concepto de un consumo (se puede escribir cualquier otro)
const CONCEPTOS_CONSUMO = [
  "Limpieza adicional",
  "Cochera",
  "Ropa de cama",
  "Toallas",
  "Late check-out",
  "Early check-in",
  "Cuna",
  "Mascota",
  "Rotura / faltante",
];

// cómo se lee cada acción del historial en el seguimiento
const TEXTO_ACCION = {
  crear: "cargó la reserva",
  editar: "editó los datos",
  "editar unidad": "cambió una unidad",
  "agregar unidad": "agregó unidades",
  "quitar unidad": "quitó una unidad",
  pago: "registró un pago",
  "pago grupo": "registró un pago",
  "cancelar grupo": "canceló la reserva",
  cancelar: "canceló",
  reactivar: "reactivó la reserva",
  adjuntar: "adjuntó un archivo",
  "borrar adjunto": "borró un archivo",
  "borrar pago": "borró un pago",
  consumo: "cargó un consumo",
  "borrar consumo": "borró un consumo",
};

let claveLocal = 0;
const nuevaClave = () => `n${++claveLocal}`;

export default function ReservaModal({ inicial, deptos, empresas, alCerrar, alGuardar }) {
  const deptoPorId = useMemo(() => new Map(deptos.map((d) => [d.id, d])), [deptos]);

  const [grupoId, setGrupoId] = useState(inicial?.grupo_id || null);
  // "Duplicar" convierte el modal en una reserva nueva con los datos de la que estaba abierta
  const [copiaDe, setCopiaDe] = useState(null);
  const editando = !copiaDe && !!(grupoId || inicial?.id);

  const [cab, setCab] = useState({ ...CABECERA_VACIA });
  const [detalle, setDetalle] = useState(null); // reserva existente, tal cual la devuelve el backend
  const [locales, setLocales] = useState(() => {
    // vino de un click en un día vacío del plano: arranca con esa unidad
    if (!inicial?.id && inicial?.depto_id) {
      const d = deptoPorId.get(inicial.depto_id);
      return [{
        clave: nuevaClave(),
        depto_id: inicial.depto_id,
        llegada: inicial.llegada,
        salida: inicial.salida,
        adultos: 1,
        menores: 0,
        tarifa_total: tarifaDe(d, inicial.llegada, inicial.salida),
      }];
    }
    return [];
  });
  // editor de unidades: null, o {modo: "agregar" | "cambiar", unidad}
  const [editor, setEditor] = useState(() =>
    !inicial?.id && !inicial?.depto_id ? { modo: "agregar" } : null
  );
  const [error, setError] = useState("");
  const [guardando, setGuardando] = useState(false);
  const [huboCambios, setHuboCambios] = useState(false); // para refrescar el panel al cerrar
  const [pago, setPago] = useState({ fecha: iso(new Date()), monto: "", metodo: "", nota: "" });
  const [subiendo, setSubiendo] = useState(false);
  const consumoVacio = () => ({ fecha: iso(new Date()), concepto: "", cantidad: "1", precio: "" });
  const [consumo, setConsumo] = useState(consumoVacio);
  const [cancelando, setCancelando] = useState(null); // null o {motivo, nota}
  const [nota, setNota] = useState("");

  // ── carga de una reserva existente ─────────────────────────────────
  const cargar = (datos) => {
    setDetalle(datos);
    setGrupoId(datos.grupo_id);
    setCab({ ...CABECERA_VACIA, ...datos.cabecera, venc_sena: datos.cabecera.venc_sena || "" });
  };

  useEffect(() => {
    if (!editando) return;
    (async () => {
      try {
        let g = grupoId;
        if (!g) g = (await api(`/reservas/${inicial.id}`)).grupo_id;
        cargar(await api(`/grupos/${g}`));
      } catch (err) {
        setError(err.message);
      }
    })();
  }, []);

  const cancelada = detalle?.estado === "cancelada";
  const esBloqueo = cab.tipo !== "reserva";
  const unidades = editando ? detalle?.unidades || [] : locales;
  const moneda = cab.moneda;
  const totalUnidades = unidades.reduce((s, u) => s + (Number(u.tarifa_total) || 0), 0);

  const campo = (k) => (e) => setCab({ ...cab, [k]: e.target.value });

  // aplica una operación sobre la reserva existente y refresca con lo que devuelve
  const operar = async (ruta, opciones) => {
    setError("");
    try {
      cargar(await api(ruta, opciones));
      setHuboCambios(true);
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    }
  };

  // ── unidades: agregar / cambiar / quitar ───────────────────────────
  const confirmarEditor = async (nuevas) => {
    if (editor.modo === "agregar") {
      if (editando) {
        if (await operar(`/grupos/${grupoId}/unidades`, { method: "POST", body: JSON.stringify(nuevas) }))
          setEditor(null);
      } else {
        setLocales([...locales, ...nuevas.map((u) => ({ ...u, clave: nuevaClave() }))]);
        setEditor(null);
      }
    } else {
      const [u] = nuevas;
      if (editando) {
        if (await operar(`/unidades/${editor.unidad.id}`, { method: "PUT", body: JSON.stringify(u) }))
          setEditor(null);
      } else {
        setLocales(locales.map((x) => (x.clave === editor.unidad.clave ? { ...x, ...u } : x)));
        setEditor(null);
      }
    }
  };

  const quitar = async (u) => {
    if (!editando) return setLocales(locales.filter((x) => x.clave !== u.clave));
    const nombre = `${u.complejo} · ${u.depto}`;
    if (!confirm(`¿Quitar ${nombre} de la reserva? El departamento queda libre.`)) return;
    await operar(`/unidades/${u.id}/quitar`, { method: "POST" });
  };

  // ── guardar cabecera / crear ───────────────────────────────────────
  const cabeceraParaEnviar = () => ({
    ...cab,
    empresa_id: cab.empresa_id ? Number(cab.empresa_id) : null,
    venc_sena: cab.venc_sena || null,
  });

  const guardar = async (e) => {
    e.preventDefault();
    setError("");
    if (!esBloqueo && !cab.huesped.trim()) return setError("Falta el nombre del huésped o una referencia.");
    setGuardando(true);
    try {
      if (editando) {
        cargar(await api(`/grupos/${grupoId}`, { method: "PUT", body: JSON.stringify(cabeceraParaEnviar()) }));
        alGuardar();
      } else {
        if (locales.length === 0) throw new Error("Agregá al menos una unidad.");
        await api("/reservas", {
          method: "POST",
          body: JSON.stringify({
            ...cabeceraParaEnviar(),
            llegada: locales.reduce((m, u) => (u.llegada < m ? u.llegada : m), locales[0].llegada),
            salida: locales.reduce((m, u) => (u.salida > m ? u.salida : m), locales[0].salida),
            unidades: locales.map(({ depto_id, llegada, salida, adultos, menores, tarifa_total }) => ({
              depto_id,
              llegada,
              salida,
              adultos: Number(adultos) || 1,
              menores: Number(menores) || 0,
              tarifa_total: esBloqueo ? 0 : Number(tarifa_total) || 0,
            })),
          }),
        });
        alGuardar();
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setGuardando(false);
    }
  };

  // ── cancelar con motivo / reactivar ─────────────────────────────
  const confirmarCancelacion = async () => {
    if (await operar(`/grupos/${grupoId}/cancelar`, { method: "POST", body: JSON.stringify(cancelando) }))
      setCancelando(null);
  };

  const reactivar = async () => {
    if (!confirm("¿Reactivar la reserva? Vuelven sus unidades, si siguen libres.")) return;
    await operar(`/grupos/${grupoId}/reactivar`, { method: "POST" });
  };

  const agregarNota = async () => {
    if (!nota.trim()) return;
    if (await operar(`/grupos/${grupoId}/notas`, { method: "POST", body: JSON.stringify({ texto: nota }) }))
      setNota("");
  };

  // ── duplicar: misma gente y mismas unidades, para otras fechas ─────
  const duplicar = () => {
    setLocales(detalle.unidades.map((u) => ({
      clave: nuevaClave(),
      depto_id: u.depto_id,
      llegada: u.llegada,
      salida: u.salida,
      adultos: u.adultos,
      menores: u.menores,
      tarifa_total: u.tarifa_total,
    })));
    setCab({ ...cab, estado: "sin_sena", venc_sena: "", facturacion: "pendiente", nro_factura: "" });
    setCopiaDe(detalle.numero);
    setDetalle(null);
    setGrupoId(null);
    setEditor(null);
    setCancelando(null);
    setError("");
  };

  // corre todas las unidades para que la primera llegada caiga en `nueva`
  // (cada una conserva sus noches) y recalcula las tarifas
  const correrFechas = (nueva) => {
    if (!nueva || !locales.length) return;
    const primera = locales.reduce((m, u) => (u.llegada < m ? u.llegada : m), locales[0].llegada);
    const dias = nochesEntre(primera, nueva) || -nochesEntre(nueva, primera);
    if (!dias) return;
    setLocales(locales.map((u) => {
      const llegada = sumarDias(u.llegada, dias);
      const salida = sumarDias(u.salida, dias);
      const tarifa = esBloqueo ? 0 : tarifaDe(deptoPorId.get(u.depto_id), llegada, salida);
      return { ...u, llegada, salida, tarifa_total: tarifa };
    }));
  };

  const cerrar = () => (huboCambios ? alGuardar() : alCerrar());

  // ── pagos y adjuntos ───────────────────────────────────────────────
  const agregarPago = async () => {
    if (!pago.monto) return;
    if (await operar(`/grupos/${grupoId}/pagos`, {
      method: "POST",
      body: JSON.stringify({ ...pago, monto: Number(pago.monto) }),
    }))
      setPago({ fecha: iso(new Date()), monto: "", metodo: "", nota: "" });
  };

  const agregarConsumo = async () => {
    if (!consumo.concepto.trim()) return setError("Falta el concepto del consumo.");
    if (consumo.precio === "" || Number(consumo.precio) < 0) return setError("Falta el precio del consumo.");
    if (!(Number(consumo.cantidad) > 0)) return setError("La cantidad tiene que ser mayor que cero.");
    if (await operar(`/grupos/${grupoId}/consumos`, {
      method: "POST",
      body: JSON.stringify({ ...consumo, cantidad: Number(consumo.cantidad), precio: Number(consumo.precio) }),
    }))
      setConsumo(consumoVacio());
  };

  const borrarConsumo = async (x) => {
    if (!confirm(`¿Borrar "${x.concepto}" (${plata(x.importe, moneda)})?`)) return;
    await operar(`/consumos/${x.id}`, { method: "DELETE" });
  };

  const subirArchivo = async (e) => {
    const archivo = e.target.files?.[0];
    e.target.value = ""; // permite volver a elegir el mismo archivo
    if (!archivo || !unidades.length) return;
    setError("");
    setSubiendo(true);
    try {
      const cuerpo = new FormData();
      cuerpo.append("archivo", archivo);
      cuerpo.append("categoria", "factura");
      // sin Content-Type: lo pone el navegador con el boundary
      const r = await fetch(`/api/admin/reservas/${unidades[0].id}/adjuntos`, {
        method: "POST",
        credentials: "same-origin",
        body: cuerpo,
      });
      if (!r.ok) {
        const d = await r.json().catch(() => ({}));
        throw new Error(d.detail || `Error ${r.status}`);
      }
      cargar(await api(`/grupos/${grupoId}`));
    } catch (err) {
      setError(err.message);
    } finally {
      setSubiendo(false);
    }
  };

  const borrarArchivo = async (id, nombre) => {
    if (!confirm(`¿Borrar "${nombre}"?`)) return;
    try {
      await api(`/adjuntos/${id}`, { method: "DELETE" });
      cargar(await api(`/grupos/${grupoId}`));
    } catch (err) {
      setError(err.message);
    }
  };

  const pesoLegible = (b) =>
    b >= 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`;

  if (editando && !detalle) {
    return (
      <div className="modal_fondo" onClick={(e) => e.target === e.currentTarget && cerrar()}>
        <div className="modal"><p className="cargando">{error || "Cargando reserva..."}</p></div>
      </div>
    );
  }

  // fechas por defecto para una unidad nueva: las de la reserva
  const fechasBase = unidades.length
    ? {
        llegada: unidades.reduce((m, u) => (u.llegada < m ? u.llegada : m), unidades[0].llegada),
        salida: unidades.reduce((m, u) => (u.salida > m ? u.salida : m), unidades[0].salida),
      }
    : { llegada: inicial?.llegada || "", salida: inicial?.salida || "" };

  const titulo = editando
    ? `${ETIQUETA_TIPO[cab.tipo] || "Reserva"} #${detalle.numero}`
    : `${ETIQUETA_TIPO[cab.tipo] || "Reserva"}${cab.tipo === "reserva" ? " nueva" : " nuevo"}${copiaDe ? ` · copia de #${copiaDe}` : ""}`;

  return (
    <div className="modal_fondo" onClick={(e) => e.target === e.currentTarget && cerrar()}>
      <form className="modal modal_reserva" onSubmit={guardar}>
        <header>
          <h2>
            {titulo}
            {unidades.length > 1 && <small className="etiqueta_grupo">{unidades.length} unidades</small>}
            {cancelada && <small className="etiqueta_grupo cancelada">cancelada</small>}
          </h2>
          <button type="button" className="cerrar" onClick={cerrar} aria-label="Cerrar">✕</button>
        </header>

        {/* ── 0. cancelada: por qué, y cómo volver atrás ───────────── */}
        {editando && cancelada && (
          <section className="barra_estado cancelada">
            <span className="punto" />
            <span>
              <b>{detalle.cancel_motivo === "no_show" ? "No-show" : "Cancelada"}</b>
              {detalle.cancel_motivo && detalle.cancel_motivo !== "no_show" && (
                <> · {MOTIVOS_CANCELACION[detalle.cancel_motivo] || detalle.cancel_motivo}</>
              )}
              {detalle.cancel_nota && <span className="gris"> — {detalle.cancel_nota}</span>}
            </span>
            <span className="espacio" />
            <button type="button" className="chico_boton" onClick={reactivar}>Reactivar</button>
          </section>
        )}

        {/* ── cancelar: con motivo ─────────────────────────────────── */}
        {cancelando && (
          <section className="panel_cancelar">
            <h3>Cancelar {unidades.length > 1 ? `la reserva completa (${unidades.length} unidades)` : "la reserva"}</h3>
            <div className="fila">
              <label>
                Motivo
                <select value={cancelando.motivo} onChange={(e) => setCancelando({ ...cancelando, motivo: e.target.value })}>
                  {Object.entries(MOTIVOS_CANCELACION).map(([k, v]) => (
                    <option key={k} value={k}>{v}</option>
                  ))}
                </select>
              </label>
              <label>
                Detalle (opcional)
                <input value={cancelando.nota} placeholder="Ej: avisó por WhatsApp que no viene"
                       onChange={(e) => setCancelando({ ...cancelando, nota: e.target.value })} />
              </label>
            </div>
            <p className="gris chico">
              Los departamentos quedan libres. Los pagos quedan registrados; si después vuelve, se puede reactivar.
            </p>
            <div className="editor_botones">
              <button type="button" onClick={() => setCancelando(null)}>Volver</button>
              <button type="button" className="peligro" onClick={confirmarCancelacion}>Confirmar cancelación</button>
            </div>
          </section>
        )}

        {/* ── 1. unidades ──────────────────────────────────────────── */}
        <section className="unidades">
          <div className="seccion_titulo">
            <h3>Unidades</h3>
            {!cancelada && !editor && (
              <button type="button" className="chico_boton" onClick={() => setEditor({ modo: "agregar" })}>
                + Agregar unidad
              </button>
            )}
          </div>

          {copiaDe && (
            <div className="aviso_copia">
              <span>Copia de la reserva #{copiaDe}: poné las fechas nuevas antes de crearla.</span>
              <label>
                Primera llegada
                <input type="date" value={fechasBase.llegada} onChange={(e) => correrFechas(e.target.value)} />
              </label>
              <small className="gris">Corre todas las unidades juntas y recalcula las tarifas.</small>
            </div>
          )}

          {unidades.length > 0 ? (
            <table className="tabla_unidades">
              <thead>
                <tr>
                  <th>Unidad</th>
                  <th>Fechas</th>
                  <th>Pax</th>
                  {!esBloqueo && <th className="num">Tarifa</th>}
                  {!esBloqueo && editando && <th className="num">Saldo</th>}
                  <th />
                </tr>
              </thead>
              <tbody>
                {unidades.map((u) => {
                  const d = deptoPorId.get(u.depto_id) || {};
                  const clave = u.id || u.clave;
                  const enEdicion = editor?.modo === "cambiar" && (editor.unidad.id || editor.unidad.clave) === clave;
                  return (
                    <tr key={clave} className={enEdicion ? "en_edicion" : ""}>
                      <td>
                        <b>{u.complejo || d.complejo} · {u.depto || d.nombre}</b>
                        <small className="gris">{detalleUnidad(d)}</small>
                      </td>
                      <td>
                        {fecha(u.llegada)} → {fecha(u.salida)}
                        <small className="gris">{noches(nochesEntre(u.llegada, u.salida))}</small>
                      </td>
                      <td>
                        {u.adultos}
                        {Number(u.menores) > 0 && <small className="gris">+{u.menores} men.</small>}
                      </td>
                      {!esBloqueo && <td className="num">{plata(u.tarifa_total, moneda)}</td>}
                      {!esBloqueo && editando && (
                        <td className={`num ${u.saldo > 0 ? "rojo" : "verde"}`}>{plata(u.saldo, moneda)}</td>
                      )}
                      <td className="acciones">
                        {!cancelada && (
                          <>
                            <button type="button" className="enlace"
                                    onClick={() => setEditor({ modo: "cambiar", unidad: u })}>
                              Cambiar
                            </button>
                            {(unidades.length > 1 || !editando) && (
                              <button type="button" className="enlace rojo" onClick={() => quitar(u)}>
                                Quitar
                              </button>
                            )}
                          </>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
              {!esBloqueo && unidades.length > 1 && (
                <tfoot>
                  <tr>
                    <td colSpan="3">Estadía</td>
                    <td className="num"><b>{plata(totalUnidades, moneda)}</b></td>
                    {editando && <td className={`num ${detalle.saldo > 0 ? "rojo" : "verde"}`}><b>{plata(detalle.saldo, moneda)}</b></td>}
                    <td />
                  </tr>
                </tfoot>
              )}
            </table>
          ) : (
            !editor && <p className="aviso">Todavía no hay unidades. Agregá al menos una.</p>
          )}

          {editor && (
            <EditorUnidad
              key={editor.modo + (editor.unidad?.id || editor.unidad?.clave || "")}
              modo={editor.modo}
              unidad={editor.unidad}
              base={fechasBase}
              deptos={deptos}
              deptoPorId={deptoPorId}
              esBloqueo={esBloqueo}
              moneda={moneda}
              // las unidades de esta misma reserva que todavía no se guardaron
              // no figuran en la disponibilidad del backend: se descuentan acá
              ocupadasLocal={editando ? [] : locales.filter((x) => x.clave !== editor.unidad?.clave)}
              alConfirmar={confirmarEditor}
              alCancelar={() => setEditor(null)}
            />
          )}

          {editando && detalle.quitadas?.length > 0 && (
            <p className="gris chico">
              Quitadas: {detalle.quitadas.map((q) => `${q.complejo} · ${q.depto}`).join(", ")}
            </p>
          )}
        </section>

        {/* ── 2. datos de la reserva ───────────────────────────────── */}
        <section className="datos_reserva">
          <h3>Datos de la reserva</h3>
          <div className="fila">
            <label>
              Tipo
              <select value={cab.tipo} onChange={campo("tipo")} disabled={editando}>
                <option value="reserva">Reserva</option>
                <option value="bloqueo">Bloqueo</option>
                <option value="interna">Ocupación interna</option>
                <option value="mantenimiento">Mantenimiento</option>
              </select>
            </label>
            {!esBloqueo && (
              <>
                <label>
                  Estado
                  <select value={cab.estado} onChange={campo("estado")} disabled={cancelada}>
                    <option value="sin_sena">Confirmada SIN seña</option>
                    <option value="con_sena">Confirmada CON seña</option>
                  </select>
                </label>
                <label>
                  Vence seña
                  <input type="date" value={cab.venc_sena || ""} onChange={campo("venc_sena")} />
                </label>
                <label>
                  Origen
                  <select value={cab.origen} onChange={campo("origen")}>
                    <option value="">—</option>
                    <option>WhatsApp</option>
                    <option>Teléfono</option>
                    <option>Email</option>
                    <option>Web</option>
                    <option>Booking</option>
                    <option>Airbnb</option>
                    <option>Otro</option>
                  </select>
                </label>
              </>
            )}
          </div>

          {!esBloqueo && (
            <>
              <div className="fila">
                <label>
                  Titular / referencia *
                  <input value={cab.huesped} onChange={campo("huesped")} required />
                </label>
                <label>
                  Empresa
                  <select value={cab.empresa_id ?? ""} onChange={(e) => setCab({ ...cab, empresa_id: e.target.value || null })}>
                    <option value="">— Particular —</option>
                    {empresas.map((e2) => (
                      <option key={e2.id} value={e2.id}>{e2.nombre}</option>
                    ))}
                  </select>
                </label>
              </div>

              <div className="fila">
                <label>
                  Teléfono
                  <input value={cab.telefono} onChange={campo("telefono")} />
                </label>
                <label>
                  Email
                  <input type="email" value={cab.email} onChange={campo("email")} />
                </label>
              </div>

              <div className="fila">
                <label>
                  Edades de los menores
                  <input value={cab.edades_menores} onChange={campo("edades_menores")} placeholder="Ej: 4 y 9 años" />
                </label>
                <label className="corto">
                  Motivo
                  <select value={cab.motivo} onChange={campo("motivo")}>
                    <option value="">—</option>
                    <option>Turismo</option>
                    <option>Trabajo</option>
                  </select>
                </label>
                <label className="corto">
                  Mascotas
                  <select value={cab.mascotas} onChange={campo("mascotas")}>
                    <option value="">—</option>
                    <option>No</option>
                    <option>Sí</option>
                  </select>
                </label>
              </div>

              <label>
                Requerimientos especiales
                <textarea rows="2" value={cab.requerimientos} onChange={campo("requerimientos")} />
              </label>

              <label>
                Datos de facturación
                <textarea rows="2" value={cab.datos_facturacion} onChange={campo("datos_facturacion")}
                          placeholder="Razón social, CUIT, condición frente al IVA" />
              </label>

              <div className="fila">
                <label className="corto">
                  Moneda
                  <select value={cab.moneda} onChange={campo("moneda")}>
                    <option>ARS</option>
                    <option>USD</option>
                  </select>
                </label>
                <label>
                  Facturación
                  <select value={cab.facturacion} onChange={campo("facturacion")}>
                    <option value="pendiente">Pendiente</option>
                    <option value="facturada">Facturada</option>
                    <option value="no_aplica">No aplica</option>
                  </select>
                </label>
                {cab.facturacion === "facturada" && (
                  <label>
                    N° factura
                    <input value={cab.nro_factura} onChange={campo("nro_factura")} />
                  </label>
                )}
              </div>
            </>
          )}

          <label>
            Notas
            <textarea rows="2" value={cab.notas} onChange={campo("notas")} />
          </label>
        </section>

        {/* ── consumos y extras (suman al total y al saldo) ────────── */}
        {editando && !esBloqueo && (
          <section className="consumos">
            <h3>
              Consumos y extras
              {detalle.consumos?.length > 0 && <> — {plata(detalle.total_consumos, moneda)}</>}
            </h3>
            {detalle.consumos?.length > 0 ? (
              <ul>
                {detalle.consumos.map((x) => (
                  <li key={x.id}>
                    {fecha(x.fecha)} — <b>{x.concepto}</b>
                    {x.cantidad !== 1 && <span className="gris"> · {x.cantidad} × {plata(x.precio, moneda)}</span>}
                    {" "}— <b>{plata(x.importe, moneda)}</b>
                    <span className="gris"> ({x.creado_por})</span>
                    {!cancelada && (
                      <button type="button" className="quitar" onClick={() => borrarConsumo(x)}
                              title="Borrar consumo">✕</button>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="gris chico">Sin consumos. Limpieza extra, cochera, ropa de cama... se suman al saldo.</p>
            )}
            {!cancelada && (
              <div className="fila consumo_nuevo">
                <input type="date" value={consumo.fecha} onChange={(e) => setConsumo({ ...consumo, fecha: e.target.value })} />
                <input list="conceptos_consumo" placeholder="Concepto" value={consumo.concepto} maxLength={200}
                       onChange={(e) => setConsumo({ ...consumo, concepto: e.target.value })} />
                <datalist id="conceptos_consumo">
                  {CONCEPTOS_CONSUMO.map((c) => <option key={c} value={c} />)}
                </datalist>
                <input type="number" className="cantidad" min="0" step="1" title="Cantidad" value={consumo.cantidad}
                       onChange={(e) => setConsumo({ ...consumo, cantidad: e.target.value })} />
                <input type="number" placeholder="Precio" min="0" step="0.01" value={consumo.precio}
                       onChange={(e) => setConsumo({ ...consumo, precio: e.target.value })} />
                <button type="button" onClick={agregarConsumo}>
                  Agregar{Number(consumo.cantidad) > 1 && consumo.precio !== ""
                    ? ` (${plata(Number(consumo.cantidad) * Number(consumo.precio), moneda)})` : ""}
                </button>
              </div>
            )}
          </section>
        )}

        {/* ── 3. pagos (solo reservas guardadas) ───────────────────── */}
        {editando && !esBloqueo && (
          <section className="pagos">
            <h3>
              Pagos — total {plata(detalle.tarifa_total, moneda)} · pagado {plata(detalle.pagado, moneda)} · saldo{" "}
              <b className={detalle.saldo > 0 ? "rojo" : "verde"}>{plata(detalle.saldo, moneda)}</b>
            </h3>

            {detalle.pagos.length > 0 && (
              <ul>
                {detalle.pagos.map((p) => (
                  <li key={p.id}>
                    {fecha(p.fecha)} — <b>{plata(p.monto, moneda)}</b>
                    {p.metodo && ` · ${p.metodo}`} {p.nota && ` · ${p.nota}`}
                    {unidades.length > 1 && <span className="gris"> · {p.depto}</span>}
                    <span className="gris"> ({p.creado_por})</span>
                  </li>
                ))}
              </ul>
            )}

            {!cancelada && (
              <>
                <div className="fila pago_nuevo">
                  <input type="date" value={pago.fecha} onChange={(e) => setPago({ ...pago, fecha: e.target.value })} />
                  <input type="number" placeholder="Monto" min="0" step="0.01" value={pago.monto}
                         onChange={(e) => setPago({ ...pago, monto: e.target.value })} />
                  <select value={pago.metodo} onChange={(e) => setPago({ ...pago, metodo: e.target.value })}>
                    <option value="">Método...</option>
                    <option>Transferencia</option>
                    <option>Efectivo</option>
                    <option>Tarjeta</option>
                    <option>Otro</option>
                  </select>
                  <button type="button" onClick={agregarPago}>Registrar pago</button>
                </div>
                {unidades.length > 1 && (
                  <p className="gris chico">El pago se reparte entre las unidades según lo que debe cada una.</p>
                )}
              </>
            )}
          </section>
        )}

        {/* ── 4. adjuntos ──────────────────────────────────────────── */}
        {editando && (
          <section className="adjuntos">
            <h3>Facturas y comprobantes</h3>
            {detalle.adjuntos?.length > 0 ? (
              <ul>
                {detalle.adjuntos.map((a) => (
                  <li key={a.id}>
                    <a href={`/api/admin/adjuntos/${a.id}`} target="_blank" rel="noopener">
                      {a.nombre}
                    </a>
                    <span className="gris">
                      {" "}· {pesoLegible(a.tamanio)} · {fecha(a.subido)} · {a.subido_por}
                    </span>
                    <button type="button" className="quitar"
                            onClick={() => borrarArchivo(a.id, a.nombre)}
                            title="Borrar archivo">✕</button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="gris chico">Todavía no hay archivos adjuntos.</p>
            )}
            <label className="subir">
              <input type="file" accept=".pdf,.jpg,.jpeg,.png,.webp"
                     onChange={subirArchivo} disabled={subiendo} />
              <span>{subiendo ? "Subiendo..." : "+ Adjuntar factura"}</span>
            </label>
            <p className="gris chico">PDF, JPG, PNG o WEBP. Hasta 10 MB por archivo.</p>
          </section>
        )}

        {/* ── 5. seguimiento ───────────────────────────────────────── */}
        {editando && (
          <details className="seguimiento" open>
            <summary>Seguimiento ({detalle.historial?.length || 0})</summary>
            <div className="fila nota_nueva">
              <input value={nota} onChange={(e) => setNota(e.target.value)} maxLength={2000}
                     placeholder="Agregar una nota: llamé y no atiende, pidió cuna, llega tarde..."
                     onKeyDown={(e) => {
                       if (e.key === "Enter") {
                         e.preventDefault();
                         agregarNota();
                       }
                     }} />
              <button type="button" onClick={agregarNota} disabled={!nota.trim()}>Agregar</button>
            </div>
            <ul>
              {(detalle.historial || []).map((h) => (
                <li key={h.id} className={h.accion === "nota" ? "es_nota" : ""}>
                  <span className="gris">{fecha(h.fecha)} {h.fecha.slice(11, 16)}</span>{" "}
                  <b>{h.usuario}</b>{" "}
                  {h.accion === "nota" ? <span>{h.detalle}</span> : (
                    <>
                      {TEXTO_ACCION[h.accion] || h.accion}
                      {h.detalle && <span className="gris"> — {h.detalle}</span>}
                    </>
                  )}
                </li>
              ))}
            </ul>
          </details>
        )}

        {editando && (
          <p className="gris chico firma">
            Cargada por <b>{detalle.creado_por || "—"}</b> el {fecha(detalle.creado)}
            {detalle.modificado && detalle.modificado !== detalle.creado && (
              <> · última modificación el {fecha(detalle.modificado)}</>
            )}
          </p>
        )}

        {error && <p className="error">{error}</p>}

        <footer>
          {editando && !cancelada && !cancelando && (
            <button type="button" className="peligro"
                    onClick={() => esBloqueo
                      ? confirm(`¿Cancelar ${(ETIQUETA_TIPO[cab.tipo] || "").toLowerCase()}? Las unidades quedan libres.`) &&
                        operar(`/grupos/${grupoId}/cancelar`, { method: "POST", body: JSON.stringify({ motivo: "otro" }) })
                      : setCancelando({ motivo: "pasajero", nota: "" })}>
              Cancelar {(ETIQUETA_TIPO[cab.tipo] || "reserva").toLowerCase()}
            </button>
          )}
          {editando && !esBloqueo && (
            <button type="button" onClick={duplicar} disabled={!!editor}
                    title="Una reserva nueva con el mismo titular y las mismas unidades, para otras fechas">
              Duplicar
            </button>
          )}
          {editando && !esBloqueo && unidades.length > 0 && (
            <>
              <a className="boton_enlace" href={`/api/admin/voucher/${unidades[0].id}`} target="_blank"
                 rel="noopener" title="Se abre en una pestaña nueva; desde ahí se guarda como PDF">
                Voucher
              </a>
              <a className="boton_enlace" href={`/api/admin/voucher/${unidades[0].id}?sin_precio=1`}
                 target="_blank" rel="noopener" title="El mismo voucher sin importes, totales ni pagos">
                Voucher sin precio
              </a>
            </>
          )}
          <span className="espacio" />
          <button type="button" onClick={cerrar}>Cerrar</button>
          {!cancelada && (
            <button type="submit" className="primario" disabled={guardando || !!editor}
                    title={editor ? "Terminá de agregar o cambiar la unidad primero" : undefined}>
              {guardando
                ? "Guardando..."
                : editando
                  ? "Guardar datos"
                  : `Crear ${ETIQUETA_TIPO[cab.tipo]?.toLowerCase() || "reserva"}${locales.length > 1 ? ` (${locales.length} unidades)` : ""}`}
            </button>
          )}
        </footer>
      </form>
    </div>
  );
}

/**
 * Elegir una o varias unidades libres (agregar) o reemplazar una (cambiar):
 * fechas, complejo, depto, gente y tarifa. Cualquier complejo.
 */
function EditorUnidad({ modo, unidad, base, deptos, deptoPorId, esBloqueo, moneda, ocupadasLocal, alConfirmar, alCancelar }) {
  const cambiando = modo === "cambiar";
  const deptoActual = cambiando ? deptoPorId.get(unidad.depto_id) : null;

  const [llegada, setLlegada] = useState(cambiando ? unidad.llegada : base.llegada);
  const [salida, setSalida] = useState(cambiando ? unidad.salida : base.salida);
  const [complejoId, setComplejoId] = useState(deptoActual ? String(deptoActual.complejo_id) : "");
  const [seleccion, setSeleccion] = useState(cambiando ? [unidad.depto_id] : []);
  const [adultos, setAdultos] = useState(cambiando ? unidad.adultos : 1);
  const [menores, setMenores] = useState(cambiando ? unidad.menores : 0);
  // tarifa a mano: solo con una unidad elegida; con varias, cada una la suya
  const [tarifaManual, setTarifaManual] = useState(cambiando ? String(unidad.tarifa_total) : null);
  const [dispo, setDispo] = useState(null);
  const [aviso, setAviso] = useState("");

  const fechasOk = llegada && salida && salida > llegada;
  const noches = nochesEntre(llegada, salida);

  useEffect(() => {
    if (!fechasOk) return setDispo(null);
    const p = new URLSearchParams({ desde: llegada, hasta: salida });
    if (cambiando && unidad.id) p.set("excluir", unidad.id);
    api(`/disponibilidad?${p}`).then(setDispo).catch(() => setDispo(null));
  }, [llegada, salida]);

  // libres por complejo, descontando las unidades de esta reserva aún sin guardar
  const libresPorComplejo = useMemo(() => {
    const mapa = new Map();
    for (const c of dispo || []) {
      mapa.set(String(c.id), {
        ...c,
        deptos_libres: c.deptos_libres.filter(
          (d) => !ocupadasLocal.some((o) => o.depto_id === d.id && seSolapan(o, { llegada, salida }))
        ),
      });
    }
    return mapa;
  }, [dispo, ocupadasLocal, llegada, salida]);

  const complejos = useMemo(() => {
    const vistos = [];
    for (const d of deptos) {
      if (!vistos.find((c) => c.id === d.complejo_id))
        vistos.push({ id: d.complejo_id, nombre: d.complejo, ubicacion: d.ubicacion });
    }
    return vistos;
  }, [deptos]);

  const complejo = libresPorComplejo.get(String(complejoId));
  const libres = complejo?.deptos_libres || [];

  // si cambian las fechas y lo elegido deja de estar libre, se saca
  useEffect(() => {
    if (!dispo) return;
    const ids = new Set(libres.map((d) => d.id));
    setSeleccion((s) => s.filter((id) => ids.has(id)));
  }, [libresPorComplejo, complejoId]);

  const elegir = (id) =>
    setSeleccion((s) =>
      cambiando ? [id] : s.includes(id) ? s.filter((x) => x !== id) : [...s, id]
    );

  const calculada = seleccion.reduce((s, id) => s + tarifaDe(deptoPorId.get(id), llegada, salida), 0);
  const unaSola = seleccion.length === 1;

  const confirmar = () => {
    setAviso("");
    if (!fechasOk) return setAviso("Revisá las fechas: la salida tiene que ser posterior a la llegada.");
    if (!seleccion.length) return setAviso("Elegí un departamento.");
    alConfirmar(
      seleccion.map((id) => ({
        depto_id: id,
        llegada,
        salida,
        adultos: Number(adultos) || 1,
        menores: Number(menores) || 0,
        tarifa_total: esBloqueo
          ? 0
          : unaSola && tarifaManual !== null && tarifaManual !== ""
            ? Number(tarifaManual)
            : tarifaDe(deptoPorId.get(id), llegada, salida),
      }))
    );
  };

  return (
    <div className="editor_unidad">
      <h4>{cambiando ? "Cambiar unidad" : "Agregar unidad"}</h4>
      <div className="fila">
        <label>
          Llegada *
          <input type="date" value={llegada}
                 onChange={(e) => {
                   const v = e.target.value;
                   setLlegada(v);
                   // que no quede al revés: corre la salida con la misma estadía
                   if (v && (!salida || salida <= v)) setSalida(sumarDias(v, Math.max(noches, 1)));
                 }} />
        </label>
        <label>
          Salida *
          <input type="date" value={salida} onChange={(e) => setSalida(e.target.value)} />
        </label>
        <label>
          Complejo
          <select value={complejoId} onChange={(e) => { setComplejoId(e.target.value); setSeleccion([]); }}>
            <option value="">Elegir...</option>
            {complejos.map((c) => {
              const d = libresPorComplejo.get(String(c.id));
              return (
                <option key={c.id} value={c.id}>
                  {c.nombre} — {c.ubicacion}
                  {d ? ` (${d.deptos_libres.length} libres)` : ""}
                </option>
              );
            })}
          </select>
        </label>
      </div>

      {!fechasOk && <p className="aviso">Elegí las fechas para ver qué hay libre.</p>}

      {fechasOk && complejo && (
        <>
          <div className="deptos_libres">
            {libres.length === 0 && <span className="gris">No hay departamentos libres en {complejo.nombre} esas fechas.</span>}
            {libres.map((d) => (
              <label key={d.id} className={`pastilla ${seleccion.includes(d.id) ? "elegida" : ""}`}>
                <input type={cambiando ? "radio" : "checkbox"} checked={seleccion.includes(d.id)}
                       onChange={() => elegir(d.id)} />
                <span className="pastilla_texto">
                  <b>{d.nombre}{cambiando && d.id === unidad.depto_id ? " (actual)" : ""}</b>
                  <small>{detalleUnidad(d)}</small>
                </span>
              </label>
            ))}
          </div>
          {complejo.minimo_noches > 1 && (
            <p className={`chico ${!esBloqueo && noches < complejo.minimo_noches ? "rojo" : "gris"}`}>
              Estadía mínima en {complejo.nombre}: {complejo.minimo_noches} noches
              {!esBloqueo && noches < complejo.minimo_noches ? ` (esta tiene ${noches}; se puede cargar igual).` : "."}
            </p>
          )}
        </>
      )}

      <div className="fila">
        <label className="corto">
          Adultos {seleccion.length > 1 && <span className="gris">(c/u)</span>}
          <input type="number" min="1" max="20" value={adultos} onChange={(e) => setAdultos(e.target.value)} />
        </label>
        <label className="corto">
          Menores
          <input type="number" min="0" max="20" value={menores} onChange={(e) => setMenores(e.target.value)} />
        </label>
        {!esBloqueo && (
          <label>
            Tarifa {unaSola ? "de la unidad" : seleccion.length > 1 ? `(${seleccion.length} unidades, cada una la suya)` : ""}
            <input type="number" min="0" step="0.01" disabled={!unaSola}
                   value={unaSola && tarifaManual !== null ? tarifaManual : calculada || ""}
                   onChange={(e) => setTarifaManual(e.target.value)} />
          </label>
        )}
      </div>

      {!esBloqueo && calculada > 0 && (
        <p className={`calculo ${unaSola && tarifaManual !== null && Number(tarifaManual) !== calculada ? "manual" : ""}`}>
          {noches} {noches === 1 ? "noche" : "noches"} · {seleccion.length}{" "}
          {seleccion.length === 1 ? "unidad" : "unidades"} = <b>{plata(calculada, moneda)}</b> con IVA
          {unaSola && tarifaManual !== null && Number(tarifaManual) !== calculada && (
            <>
              {" — "}
              <button type="button" className="enlace" onClick={() => setTarifaManual(String(calculada))}>
                usar este precio
              </button>
            </>
          )}
        </p>
      )}

      {aviso && <p className="error">{aviso}</p>}

      <div className="editor_botones">
        <button type="button" onClick={alCancelar}>Cancelar</button>
        <button type="button" className="primario" onClick={confirmar} disabled={!seleccion.length}>
          {cambiando ? "Aplicar cambio" : seleccion.length > 1 ? `Agregar ${seleccion.length} unidades` : "Agregar"}
        </button>
      </div>
    </div>
  );
}
