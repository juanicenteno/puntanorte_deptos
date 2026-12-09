import { useEffect, useMemo, useState } from "react";
import { api, fecha, iso, plata } from "./api.js";

// "Monoambiente · 1 matrimonial + 1 individual · 3 pax": lo que hace falta
// para elegir la unidad correcta sin ir a mirar la planilla
const detalleUnidad = (d) =>
  [d.tipologia, d.camas, d.capacidad ? `${d.capacidad} pax` : ""].filter(Boolean).join(" · ");

const VACIA = {
  tipo: "reserva",
  complejo_id: "",
  tipologia: "",
  cantidad: 1,
  depto_ids: [],
  depto_id: 0,
  empresa_id: null,
  huesped: "",
  adultos: 1,
  menores: 0,
  edades_menores: "",
  motivo: "",
  mascotas: "",
  requerimientos: "",
  telefono: "",
  email: "",
  datos_facturacion: "",
  llegada: "",
  salida: "",
  estado: "sin_sena",
  venc_sena: "",
  tarifa_total: 0,
  moneda: "ARS",
  origen: "",
  facturacion: "pendiente",
  nro_factura: "",
  notas: "",
};

export default function ReservaModal({ inicial, deptos, empresas, alCerrar, alGuardar }) {
  const editando = !!inicial?.id;

  // Si vino de un click en el plano, arranca con ese depto y su complejo elegidos
  const deptoInicial = inicial?.depto_id ? deptos.find((d) => d.id === inicial.depto_id) : null;

  const [r, setR] = useState({
    ...VACIA,
    ...inicial,
    complejo_id: inicial?.complejo_id || deptoInicial?.complejo_id || "",
    venc_sena: inicial?.venc_sena || "",
    // filtro de tipo del alta: arranca sin filtro (una reserva existente
    // trae la tipología de su unidad, que acá no corresponde)
    tipologia: "",
  });
  const [modo, setModo] = useState(deptoInicial && !editando ? "manual" : "auto");
  const [seleccion, setSeleccion] = useState(deptoInicial && !editando ? [deptoInicial.id] : []);
  const [dispo, setDispo] = useState(null);
  const [detalle, setDetalle] = useState(null);
  const [error, setError] = useState("");
  const [guardando, setGuardando] = useState(false);
  const [pago, setPago] = useState({ fecha: iso(new Date()), monto: "", metodo: "", nota: "" });
  const [tarifaManual, setTarifaManual] = useState(editando);
  const [subiendo, setSubiendo] = useState(false);

  const esBloqueo = r.tipo !== "reserva";
  const ETIQUETA_TIPO = {
    reserva: "Reserva",
    bloqueo: "Bloqueo",
    interna: "Ocupación interna",
    mantenimiento: "Mantenimiento",
  };
  const fechasOk = r.llegada && r.salida && r.salida > r.llegada;

  useEffect(() => {
    if (editando) api(`/reservas/${inicial.id}`).then(setDetalle).catch(() => {});
  }, [inicial?.id]);

  // disponibilidad en vivo según las fechas elegidas
  useEffect(() => {
    if (!fechasOk) {
      setDispo(null);
      return;
    }
    const p = new URLSearchParams({ desde: r.llegada, hasta: r.salida });
    if (editando) p.set("excluir", inicial.id);
    api(`/disponibilidad?${p}`).then(setDispo).catch(() => setDispo(null));
  }, [r.llegada, r.salida, inicial?.id]);

  const complejoElegido = dispo?.find((c) => String(c.id) === String(r.complejo_id));

  // tipologías del complejo elegido, con cuántas quedan libres de cada una
  const tipologias = useMemo(() => {
    const libres = complejoElegido?.deptos_libres || [];
    const vistas = [];
    for (const d of deptos) {
      if (String(d.complejo_id) !== String(r.complejo_id) || !d.vendible || !d.tipologia) continue;
      if (!vistas.includes(d.tipologia)) vistas.push(d.tipologia);
    }
    return vistas.map((t) => ({
      nombre: t,
      libres: libres.filter((d) => d.tipologia === t).length,
    }));
  }, [deptos, r.complejo_id, complejoElegido]);

  // libres que respetan el filtro de tipo (sin filtro: todas)
  const libresDelTipo = useMemo(
    () =>
      (complejoElegido?.deptos_libres || []).filter(
        (d) => !r.tipologia || d.tipologia === r.tipologia
      ),
    [complejoElegido, r.tipologia]
  );

  const noches = useMemo(() => {
    if (!fechasOk) return 0;
    return Math.round(
      (new Date(r.salida + "T12:00:00") - new Date(r.llegada + "T12:00:00")) / 86400000
    );
  }, [r.llegada, r.salida, fechasOk]);

  // qué unidades se van a cobrar: las elegidas a mano, la que se está
  // editando, o las primeras libres que tomaría la asignación automática
  const unidadesElegidas = useMemo(() => {
    const libres = complejoElegido?.deptos_libres || [];
    if (editando) return libres.filter((d) => d.id === Number(r.depto_id));
    if (modo === "manual") return libres.filter((d) => seleccion.includes(d.id));
    return libresDelTipo.slice(0, Number(r.cantidad) || 1);
  }, [complejoElegido, libresDelTipo, modo, seleccion, r.cantidad, r.depto_id, editando]);

  const tarifaPorNoche = unidadesElegidas.reduce((s, d) => s + (d.tarifa_neta || 0), 0);
  const tarifaCalculada = Math.round(tarifaPorNoche * noches * 1.21);

  // mientras no la toquen a mano, el total se recalcula solo
  useEffect(() => {
    if (tarifaManual || esBloqueo || !tarifaCalculada) return;
    setR((prev) =>
      Number(prev.tarifa_total) === tarifaCalculada
        ? prev
        : { ...prev, tarifa_total: tarifaCalculada }
    );
  }, [tarifaCalculada, tarifaManual, esBloqueo]);
  const complejos = useMemo(() => {
    const vistos = [];
    for (const d of deptos) {
      if (!vistos.find((c) => c.id === d.complejo_id))
        vistos.push({ id: d.complejo_id, nombre: d.complejo, ubicacion: d.ubicacion });
    }
    return vistos;
  }, [deptos]);

  // el depto actual de una reserva que se está editando también es "elegible"
  const libresParaEditar = complejoElegido
    ? complejoElegido.deptos_libres
    : [];

  const campo = (k) => (e) => setR({ ...r, [k]: e.target.value });

  const alternarDepto = (id) =>
    setSeleccion((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  const guardar = async (e) => {
    e.preventDefault();
    setError("");
    if (!fechasOk) return setError("Revisá las fechas: la salida debe ser posterior a la llegada.");
    if (!editando && modo === "manual" && seleccion.length === 0)
      return setError("Elegí al menos un departamento, o pasá a asignación automática.");
    setGuardando(true);
    try {
      const base = {
        tipo: r.tipo,
        empresa_id: r.empresa_id ? Number(r.empresa_id) : null,
        huesped: r.huesped,
        adultos: Number(r.adultos) || 1,
        menores: Number(r.menores) || 0,
        edades_menores: r.edades_menores,
        motivo: r.motivo,
        mascotas: r.mascotas,
        requerimientos: r.requerimientos,
        telefono: r.telefono,
        email: r.email,
        datos_facturacion: r.datos_facturacion,
        llegada: r.llegada,
        salida: r.salida,
        estado: r.estado,
        venc_sena: r.venc_sena || null,
        tarifa_total: Number(r.tarifa_total) || 0,
        moneda: r.moneda,
        origen: r.origen,
        facturacion: r.facturacion,
        nro_factura: r.nro_factura,
        notas: r.notas,
      };
      if (editando) {
        await api(`/reservas/${inicial.id}`, {
          method: "PUT",
          body: JSON.stringify({ ...base, depto_id: Number(r.depto_id) }),
        });
      } else {
        await api("/reservas", {
          method: "POST",
          body: JSON.stringify({
            ...base,
            complejo_id: r.complejo_id ? Number(r.complejo_id) : null,
            cantidad: Number(r.cantidad) || 1,
            tipologia: modo === "auto" ? r.tipologia : "",
            depto_ids: modo === "manual" ? seleccion : [],
            // que el backend le ponga a cada unidad su propia tarifa
            tarifa_automatica: !tarifaManual,
          }),
        });
      }
      alGuardar();
    } catch (err) {
      setError(err.message);
    } finally {
      setGuardando(false);
    }
  };

  const cancelar = async (todoElGrupo) => {
    const g = detalle?.grupo;
    const texto = todoElGrupo
      ? `¿Cancelar las ${g.cantidad} unidades de esta reserva?`
      : "¿Cancelar esta unidad? El departamento queda liberado.";
    if (!confirm(texto)) return;
    await api(
      todoElGrupo ? `/grupos/${detalle.grupo_id}/cancelar` : `/reservas/${inicial.id}/cancelar`,
      { method: "POST" }
    );
    alGuardar();
  };

  const agregarPago = async (alGrupo) => {
    if (!pago.monto) return;
    setError("");
    try {
      const ruta = alGrupo ? `/grupos/${detalle.grupo_id}/pagos` : `/reservas/${inicial.id}/pagos`;
      setDetalle(await api(ruta, { method: "POST", body: JSON.stringify({ ...pago, monto: Number(pago.monto) }) }));
      setPago({ fecha: iso(new Date()), monto: "", metodo: "", nota: "" });
    } catch (err) {
      setError(err.message);
    }
  };

  const subirArchivo = async (e) => {
    const archivo = e.target.files?.[0];
    e.target.value = ""; // permite volver a elegir el mismo archivo
    if (!archivo) return;
    setError("");
    setSubiendo(true);
    try {
      const cuerpo = new FormData();
      cuerpo.append("archivo", archivo);
      cuerpo.append("categoria", "factura");
      // sin Content-Type: lo pone el navegador con el boundary
      const r = await fetch(`/api/admin/reservas/${inicial.id}/adjuntos`, {
        method: "POST",
        credentials: "same-origin",
        body: cuerpo,
      });
      if (!r.ok) {
        const d = await r.json().catch(() => ({}));
        throw new Error(d.detail || `Error ${r.status}`);
      }
      setDetalle(await api(`/reservas/${inicial.id}`));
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
      setDetalle(await api(`/reservas/${inicial.id}`));
    } catch (err) {
      setError(err.message);
    }
  };

  const pesoLegible = (b) =>
    b >= 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`;

  const grupo = detalle?.grupo;
  const cantidadFinal = editando ? 1 : modo === "manual" ? seleccion.length : Number(r.cantidad) || 1;

  return (
    <div className="modal_fondo" onClick={(e) => e.target === e.currentTarget && alCerrar()}>
      <form className="modal" onSubmit={guardar}>
        <header>
          <h2>
            {editando
              ? `${ETIQUETA_TIPO[r.tipo] || "Reserva"} #${inicial.id}`
              : `${ETIQUETA_TIPO[r.tipo] || "Reserva"}${r.tipo === "reserva" ? " nueva" : " nuevo"}`}
            {grupo && <small className="etiqueta_grupo">grupo de {grupo.cantidad} deptos</small>}
          </h2>
          <button type="button" className="cerrar" onClick={alCerrar} aria-label="Cerrar">✕</button>
        </header>

        {/* ── 1. fechas ─────────────────────────────────────────── */}
        <div className="fila">
          <label>
            Tipo
            <select value={r.tipo} onChange={campo("tipo")} disabled={editando}>
              <option value="reserva">Reserva</option>
              <option value="bloqueo">Bloqueo</option>
              <option value="interna">Ocupación interna</option>
              <option value="mantenimiento">Mantenimiento</option>
            </select>
          </label>
          <label>
            Llegada *
            <input type="date" value={r.llegada} onChange={campo("llegada")} required />
          </label>
          <label>
            Salida *
            <input type="date" value={r.salida} onChange={campo("salida")} required />
          </label>
        </div>

        {/* ── 2. complejo + disponibilidad ──────────────────────── */}
        <div className="fila">
          <label>
            Complejo *
            <select value={r.complejo_id} onChange={(e) => { setR({ ...r, complejo_id: e.target.value, tipologia: "" }); setSeleccion([]); }} required>
              <option value="">Elegir...</option>
              {complejos.map((c) => {
                const d = dispo?.find((x) => x.id === c.id);
                return (
                  <option key={c.id} value={c.id}>
                    {c.nombre} — {c.ubicacion}
                    {d ? ` (${d.libres} de ${d.total} libres)` : ""}
                  </option>
                );
              })}
            </select>
          </label>
          {!editando && r.complejo_id && tipologias.length > 1 && (
            <label>
              Tipo
              <select value={r.tipologia} onChange={campo("tipologia")}>
                <option value="">Cualquiera</option>
                {tipologias.map((t) => (
                  <option key={t.nombre} value={t.nombre}>
                    {t.nombre}
                    {complejoElegido ? ` (${t.libres} libres)` : ""}
                  </option>
                ))}
              </select>
            </label>
          )}
          {!editando && modo === "auto" && (
            <label className="corto">
              Cantidad de deptos
              <input type="number" min="1" max={libresDelTipo.length || 22} value={r.cantidad}
                     onChange={campo("cantidad")} />
            </label>
          )}
        </div>

        {!fechasOk && <p className="aviso">Elegí las fechas para ver la disponibilidad.</p>}

        {fechasOk && complejoElegido && (
          <div className={`dispo ${libresDelTipo.length === 0 ? "sin" : ""}`}>
            {r.tipologia ? (
              <>
                <b>{libresDelTipo.length}</b> {r.tipologia.toLowerCase()} libres en{" "}
                {complejoElegido.nombre} del {fecha(r.llegada)} al {fecha(r.salida)}
                <span className="gris"> ({complejoElegido.libres} de {complejoElegido.total} en total)</span>
              </>
            ) : (
              <>
                <b>{complejoElegido.libres}</b> de {complejoElegido.total} departamentos libres en{" "}
                {complejoElegido.nombre} del {fecha(r.llegada)} al {fecha(r.salida)}
              </>
            )}
            {!editando && modo === "auto" && cantidadFinal > libresDelTipo.length && (
              <span className="rojo"> — pediste {cantidadFinal}, no alcanza.</span>
            )}
          </div>
        )}

        {/* ── 3. asignación de unidades ─────────────────────────── */}
        {!editando && fechasOk && complejoElegido && (
          <>
            <div className="fila radios">
              <label className="radio">
                <input type="radio" checked={modo === "auto"} onChange={() => setModo("auto")} />
                Asignar automáticamente
              </label>
              <label className="radio">
                <input type="radio" checked={modo === "manual"} onChange={() => setModo("manual")} />
                Elegir los departamentos
              </label>
            </div>
            {modo === "manual" && (
              <div className="deptos_libres">
                {libresDelTipo.length === 0 && (
                  <span className="gris">No hay departamentos libres en esas fechas.</span>
                )}
                {libresDelTipo.map((d) => (
                  <label key={d.id} className={`pastilla ${seleccion.includes(d.id) ? "elegida" : ""}`}>
                    <input type="checkbox" checked={seleccion.includes(d.id)}
                           onChange={() => alternarDepto(d.id)} />
                    <span className="pastilla_texto">
                      <b>{d.nombre}</b>
                      <small>{detalleUnidad(d)}</small>
                    </span>
                  </label>
                ))}
              </div>
            )}
          </>
        )}

        {editando && (
          <label>
            Departamento
            <select value={r.depto_id} onChange={campo("depto_id")}>
              <option value={inicial.depto_id}>
                {inicial.complejo} · {inicial.depto} (actual)
              </option>
              {libresParaEditar
                .filter((d) => d.id !== inicial.depto_id)
                .map((d) => (
                  <option key={d.id} value={d.id}>{d.nombre} — {detalleUnidad(d)} (libre)</option>
                ))}
            </select>
          </label>
        )}

        {/* ── 4. datos del huésped ──────────────────────────────── */}
        {!esBloqueo && (
          <>
            <div className="fila">
              <label>
                Huésped / referencia *
                <input value={r.huesped} onChange={campo("huesped")} required />
              </label>
              <label>
                Empresa
                <select value={r.empresa_id ?? ""} onChange={(e) => setR({ ...r, empresa_id: e.target.value || null })}>
                  <option value="">— Particular —</option>
                  {empresas.map((e2) => (
                    <option key={e2.id} value={e2.id}>{e2.nombre}</option>
                  ))}
                </select>
              </label>
              <label className="corto">
                Adultos {cantidadFinal > 1 && <span className="gris">(por depto)</span>}
                <input type="number" min="1" max="60" value={r.adultos} onChange={campo("adultos")} />
              </label>
            </div>

            <div className="fila">
              <label>
                Estado
                <select value={r.estado} onChange={campo("estado")}>
                  <option value="sin_sena">Confirmada SIN seña</option>
                  <option value="con_sena">Confirmada CON seña</option>
                </select>
              </label>
              <label>
                Vence seña
                <input type="date" value={r.venc_sena || ""} onChange={campo("venc_sena")} />
              </label>
              <label>
                Origen
                <select value={r.origen} onChange={campo("origen")}>
                  <option value="">—</option>
                  <option>WhatsApp</option>
                  <option>Teléfono</option>
                  <option>Email</option>
                  <option>Web</option>
                  <option>Otro</option>
                </select>
              </label>
            </div>

            <div className="fila">
              <label className="corto">
                Menores
                <input type="number" min="0" max="30" value={r.menores} onChange={campo("menores")} />
              </label>
              <label>
                Edades de los menores
                <input value={r.edades_menores} onChange={campo("edades_menores")} placeholder="Ej: 4 y 9 años" />
              </label>
              <label className="corto">
                Motivo
                <select value={r.motivo} onChange={campo("motivo")}>
                  <option value="">—</option>
                  <option>Turismo</option>
                  <option>Trabajo</option>
                </select>
              </label>
              <label className="corto">
                Mascotas
                <select value={r.mascotas} onChange={campo("mascotas")}>
                  <option value="">—</option>
                  <option>No</option>
                  <option>Sí</option>
                </select>
              </label>
            </div>

            <div className="fila">
              <label>
                Teléfono
                <input value={r.telefono} onChange={campo("telefono")} />
              </label>
              <label>
                Email
                <input type="email" value={r.email} onChange={campo("email")} />
              </label>
            </div>

            <label>
              Requerimientos especiales
              <textarea rows="2" value={r.requerimientos} onChange={campo("requerimientos")} />
            </label>

            <label>
              Datos de facturación
              <textarea rows="2" value={r.datos_facturacion} onChange={campo("datos_facturacion")}
                        placeholder="Razón social, CUIT, condición frente al IVA" />
            </label>

            <div className="fila">
              <label>
                Tarifa {cantidadFinal > 1 ? "TOTAL (se reparte entre los deptos)" : "total"}
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={r.tarifa_total}
                  onChange={(e) => {
                    setTarifaManual(true);
                    setR({ ...r, tarifa_total: e.target.value });
                  }}
                />
              </label>
              <label className="corto">
                Moneda
                <select value={r.moneda} onChange={campo("moneda")}>
                  <option>ARS</option>
                  <option>USD</option>
                </select>
              </label>
              <label>
                Facturación
                <select value={r.facturacion} onChange={campo("facturacion")}>
                  <option value="pendiente">Pendiente</option>
                  <option value="facturada">Facturada</option>
                  <option value="no_aplica">No aplica</option>
                </select>
              </label>
              {r.facturacion === "facturada" && (
                <label className="corto">
                  N° factura
                  <input value={r.nro_factura} onChange={campo("nro_factura")} />
                </label>
              )}
            </div>

            {tarifaCalculada > 0 && (
              <p className={`calculo ${tarifaManual ? "manual" : ""}`}>
                {noches} {noches === 1 ? "noche" : "noches"} ·{" "}
                {unidadesElegidas.length}{" "}
                {unidadesElegidas.length === 1 ? "depto" : "deptos"} ·{" "}
                {plata(Math.round(tarifaPorNoche * 1.21), r.moneda)} por noche ={" "}
                <b>{plata(tarifaCalculada, r.moneda)}</b>
                {tarifaManual ? (
                  <>
                    {" — "}
                    <button
                      type="button"
                      className="enlace"
                      onClick={() => {
                        setTarifaManual(false);
                        setR({ ...r, tarifa_total: tarifaCalculada });
                      }}
                    >
                      usar este precio
                    </button>
                  </>
                ) : (
                  " (calculado automáticamente)"
                )}
              </p>
            )}
          </>
        )}

        <label>
          Notas
          <textarea rows="2" value={r.notas} onChange={campo("notas")} />
        </label>

        {/* ── 5. pagos (solo al editar) ─────────────────────────── */}
        {editando && !esBloqueo && detalle && (
          <section className="pagos">
            {grupo ? (
              <>
                <h3>
                  Grupo de {grupo.cantidad} deptos — total {plata(grupo.tarifa_total, detalle.moneda)} ·
                  pagado {plata(grupo.pagado, detalle.moneda)} · saldo{" "}
                  <b className={grupo.saldo > 0 ? "rojo" : "verde"}>{plata(grupo.saldo, detalle.moneda)}</b>
                </h3>
                <p className="gris chico">{grupo.deptos.join(" · ")}</p>
              </>
            ) : (
              <h3>
                Pagos — pagado {plata(detalle.pagado, detalle.moneda)} · saldo{" "}
                <b className={detalle.saldo > 0 ? "rojo" : "verde"}>{plata(detalle.saldo, detalle.moneda)}</b>
              </h3>
            )}

            {detalle.pagos.length > 0 && (
              <ul>
                {detalle.pagos.map((p) => (
                  <li key={p.id}>
                    {fecha(p.fecha)} — <b>{plata(p.monto, detalle.moneda)}</b>
                    {p.metodo && ` · ${p.metodo}`} {p.nota && ` · ${p.nota}`}
                    <span className="gris"> ({p.creado_por})</span>
                  </li>
                ))}
              </ul>
            )}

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
              <button type="button" onClick={() => agregarPago(!!grupo)}>
                {grupo ? "Pago del grupo" : "Registrar pago"}
              </button>
            </div>
            {grupo && <p className="gris chico">El pago del grupo se reparte entre sus {grupo.cantidad} unidades.</p>}
          </section>
        )}

        {editando && detalle && (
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

        {editando && (
          <p className="gris chico firma">
            Cargada por <b>{inicial.creado_por || "—"}</b> el {fecha(inicial.creado)}
            {inicial.modificado && inicial.modificado !== inicial.creado && (
              <> · última modificación el {fecha(inicial.modificado)}</>
            )}
          </p>
        )}

        {error && <p className="error">{error}</p>}

        <footer>
          {editando && (
            <>
              <button type="button" className="peligro" onClick={() => cancelar(false)}>
                Cancelar {grupo ? "esta unidad" : (ETIQUETA_TIPO[r.tipo] || "reserva").toLowerCase()}
              </button>
              {grupo && (
                <button type="button" className="peligro" onClick={() => cancelar(true)}>
                  Cancelar las {grupo.cantidad}
                </button>
              )}
            </>
          )}
          {editando && !esBloqueo && (
            <a
              className="boton_enlace"
              href={`/api/admin/voucher/${inicial.id}`}
              target="_blank"
              rel="noopener"
              title="Se abre en una pestana nueva; desde ahi se guarda como PDF"
            >
              Voucher
            </a>
          )}
          {editando && !esBloqueo && (
            <a
              className="boton_enlace"
              href={`/api/admin/voucher/${inicial.id}?sin_precio=1`}
              target="_blank"
              rel="noopener"
              title="El mismo voucher sin importes, totales ni pagos"
            >
              Voucher sin precio
            </a>
          )}
          <span className="espacio" />
          <button type="button" onClick={alCerrar}>Cerrar</button>
          <button type="submit" className="primario" disabled={guardando}>
            {guardando
              ? "Guardando..."
              : editando
                ? "Guardar"
                : `Crear ${cantidadFinal > 1 ? `${cantidadFinal} reservas` : "reserva"}`}
          </button>
        </footer>
      </form>
    </div>
  );
}
