import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, fecha, iso, noches, plata, ESTADOS, TIPOS_OCUPACION } from "./api.js";
import Exportar from "./Exportar.jsx";

const DIA_MS = 86400000;
const DIAS_POR_DEFECTO = 31;
const MAX_DIAS = 120;  // más que esto se vuelve ilegible y pesado
const DIAS = ["D", "L", "M", "M", "J", "V", "S"];
const MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];
const IVA = 1.21;
const UMBRAL_PX = 5; // menos que esto es un click, no un arrastre
const PLEGADOS = "plano_plegados";

/** Rango por defecto: desde anteayer, un mes para adelante. */
function rangoInicial() {
  const d = new Date();
  d.setDate(d.getDate() - 2);
  d.setHours(12, 0, 0, 0);
  const f = new Date(d.getTime() + (DIAS_POR_DEFECTO - 1) * DIA_MS);
  return { desde: iso(d), hasta: iso(f) };
}

const seSolapan = (l1, s1, l2, s2) => l1 < s2 && s1 > l2;

/** La celda (depto + día) que está bajo el puntero, o null. */
function celdaEn(x, y) {
  const el = document.elementFromPoint(x, y)?.closest?.("[data-dia]");
  return el ? { depto: Number(el.dataset.depto), dia: Number(el.dataset.dia) } : null;
}

/*
 * Arrastres en el plano:
 *  - "crear":  sobre días libres de una unidad → abre una reserva nueva con esas noches
 *  - "mover":  una barra a otra unidad y/o a otras fechas (conserva las noches)
 *  - "inicio" / "fin": un borde de la barra → cambia la llegada o la salida
 * Al soltar se pide confirmación y se guarda con PUT /unidades/{id}.
 */
export default function Plano({ version, abrirReserva }) {
  const [rango, setRango] = useState(rangoInicial);
  const [datos, setDatos] = useState(null);
  const [recargas, setRecargas] = useState(0);
  // reserva bajo el mouse: se resaltan todas sus unidades en el plano
  const [grupoResaltado, setGrupoResaltado] = useState(null);
  const [tip, setTip] = useState(null); // {r, x, y}
  const [arrastre, setArrastre] = useState(null);
  const arrastreRef = useRef(null);
  arrastreRef.current = arrastre;
  const [plegados, setPlegados] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(PLEGADOS) || "[]");
    } catch {
      return [];
    }
  });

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
  }, [desde, hasta, version, recargas]);

  const deptoPorId = useMemo(() => {
    const m = new Map();
    for (const c of datos?.complejos || []) for (const d of c.deptos) m.set(d.id, { ...d, complejo: c.nombre });
    return m;
  }, [datos]);

  const indice = (fechaIso) => Math.round((new Date(fechaIso + "T12:00:00") - dias[0]) / DIA_MS);
  const fechaDe = (i) => iso(new Date(dias[0].getTime() + i * DIA_MS));

  // ── qué propone el arrastre en curso (unidad y fechas nuevas) ──────
  const propuesta = (a) => {
    if (!a?.activo) return null;
    if (a.tipo === "crear") {
      const [i, j] = a.b < a.a ? [a.b, a.a] : [a.a, a.b];
      return { depto_id: a.depto, llegada: fechaDe(i), salida: fechaDe(j + 1), ok: true };
    }
    const r = a.r;
    let depto_id = r.depto_id, llegada = r.llegada, salida = r.salida;
    if (a.tipo === "mover") {
      const delta = a.dia - a.agarre;
      depto_id = a.depto;
      llegada = fechaDe(indice(r.llegada) + delta);
      salida = fechaDe(indice(r.salida) + delta);
    } else if (a.tipo === "inicio") {
      llegada = fechaDe(Math.min(a.dia, indice(r.salida) - 1));
    } else {
      salida = fechaDe(Math.max(a.dia + 1, indice(r.llegada) + 1));
    }
    const choca = datos.reservas.find((x) =>
      x.id !== r.id && x.depto_id === depto_id && seSolapan(llegada, salida, x.llegada, x.salida));
    const cambio = depto_id !== r.depto_id || llegada !== r.llegada || salida !== r.salida;
    return { depto_id, llegada, salida, ok: !choca, choca, cambio };
  };

  // ── eventos globales mientras se arrastra ──────────────────────────
  useEffect(() => {
    if (!arrastre) return;
    const mover = (e) => {
      const a = arrastreRef.current;
      if (!a) return;
      const activo = a.activo || Math.hypot(e.clientX - a.x0, e.clientY - a.y0) > UMBRAL_PX;
      const c = activo ? celdaEn(e.clientX, e.clientY) : null;
      let sig = { ...a, activo };
      if (c) {
        if (a.tipo === "crear") {
          // solo en la misma unidad y sin pasar por encima de días ocupados
          if (c.depto === a.depto) sig.b = Math.min(Math.max(c.dia, a.min), a.max);
        } else {
          sig.dia = c.dia;
          if (a.tipo === "mover") sig.depto = c.depto;
        }
      }
      if (activo) setTip(null);
      setArrastre(sig);
    };
    const soltar = () => {
      const a = arrastreRef.current;
      setArrastre(null);
      if (!a) return;
      if (!a.activo) {
        // fue un click
        if (a.tipo === "crear") abrirReserva({ depto_id: a.depto, llegada: fechaDe(a.a), salida: fechaDe(a.a + 1) });
        else abrirReserva(a.r);
        return;
      }
      const p = propuesta(a);
      if (a.tipo === "crear") abrirReserva({ depto_id: p.depto_id, llegada: p.llegada, salida: p.salida });
      else if (p.cambio) guardarCambio(a.r, p);
    };
    const escape = (e) => e.key === "Escape" && setArrastre(null);
    window.addEventListener("pointermove", mover);
    window.addEventListener("pointerup", soltar);
    window.addEventListener("keydown", escape);
    return () => {
      window.removeEventListener("pointermove", mover);
      window.removeEventListener("pointerup", soltar);
      window.removeEventListener("keydown", escape);
    };
  }, [!!arrastre]);

  const guardarCambio = async (r, p) => {
    if (!p.ok) {
      alert(`No se puede: ${deptoPorId.get(p.depto_id)?.nombre} está ocupado por ` +
        `${p.choca.huesped || TIPOS_OCUPACION[p.choca.tipo]?.nombre || "otra reserva"} ` +
        `del ${fecha(p.choca.llegada)} al ${fecha(p.choca.salida)}.`);
      return;
    }
    const antes = deptoPorId.get(r.depto_id) || {};
    const despues = deptoPorId.get(p.depto_id) || {};
    const nochesAntes = indice(r.salida) - indice(r.llegada);
    const nochesDespues = indice(p.salida) - indice(p.llegada);
    // la tarifa se conserva si no cambian las noches ni el precio del depto
    // (así no se pisa un precio cargado a mano); si no, se recalcula
    const mismaTarifa = r.tipo !== "reserva" ||
      (nochesAntes === nochesDespues && (antes.tarifa_neta || 0) === (despues.tarifa_neta || 0));
    const tarifaNueva = Math.round((despues.tarifa_neta || 0) * IVA) * nochesDespues;
    const lineas = [
      `${p.depto_id === r.depto_id ? "Cambiar las fechas de" : "Mover"} R${r.numero || r.id} · ` +
        `${r.huesped || TIPOS_OCUPACION[r.tipo]?.nombre || ""}`,
      "",
      `De: ${antes.complejo} · ${antes.nombre} — ${fecha(r.llegada)} al ${fecha(r.salida)} (${noches(nochesAntes)})`,
      `A:  ${despues.complejo} · ${despues.nombre} — ${fecha(p.llegada)} al ${fecha(p.salida)} (${noches(nochesDespues)})`,
    ];
    if (r.tipo === "reserva") {
      lineas.push(mismaTarifa
        ? `Tarifa: se mantiene en ${plata(r.tarifa_total, r.moneda)}`
        : `Tarifa: pasa de ${plata(r.tarifa_total, r.moneda)} a ${plata(tarifaNueva, r.moneda)}`);
    }
    const pax = (Number(r.adultos) || 0) + (Number(r.menores) || 0);
    if (despues.capacidad && pax > despues.capacidad) {
      lineas.push(`Ojo: son ${pax} personas y ${despues.nombre} es para ${despues.capacidad}.`);
    }
    if (!confirm(lineas.join("\n"))) return;
    try {
      await api(`/unidades/${r.id}`, {
        method: "PUT",
        body: JSON.stringify({
          depto_id: p.depto_id,
          llegada: p.llegada,
          salida: p.salida,
          adultos: r.adultos,
          menores: r.menores,
          tarifa_total: mismaTarifa ? r.tarifa_total : null,
        }),
      });
    } catch (err) {
      alert(err.message);
    }
    setRecargas((n) => n + 1);
  };

  // ── inicio de cada arrastre ────────────────────────────────────────
  const empezarCrear = (e, depto, i, ocupadas) => {
    if (e.button !== 0) return;
    e.preventDefault();
    // hasta dónde se puede estirar sin pisar otra reserva
    let min = i, max = i;
    while (min - 1 >= 0 && !ocupadas.has(min - 1)) min--;
    while (max + 1 < dias.length && !ocupadas.has(max + 1)) max++;
    setArrastre({ tipo: "crear", depto: depto.id, a: i, b: i, min, max, x0: e.clientX, y0: e.clientY });
  };

  const empezarBarra = (e, r, tipo) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    const fila = e.currentTarget.closest(".fila_celdas").getBoundingClientRect();
    const dia = Math.floor(((e.clientX - fila.left) / fila.width) * dias.length);
    setArrastre({ tipo, r, agarre: dia, dia, depto: r.depto_id, x0: e.clientX, y0: e.clientY });
  };

  const plegar = (id) => {
    const nuevos = plegados.includes(id) ? plegados.filter((x) => x !== id) : [...plegados, id];
    setPlegados(nuevos);
    localStorage.setItem(PLEGADOS, JSON.stringify(nuevos));
  };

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

  // las unidades de cada reserva (para resaltar y para el tooltip)
  const porGrupo = {};
  for (const r of datos.reservas) {
    if (r.grupo_id) (porGrupo[r.grupo_id] ||= []).push(r);
  }

  const prop = propuesta(arrastre);
  const fantasma = prop && (arrastre.tipo === "crear" || prop.cambio)
    ? { ...prop, ini: indice(prop.llegada), fin: indice(prop.salida), crear: arrastre.tipo === "crear" }
    : null;

  return (
    <div className="plano">
      <div className="plano_nav">
        <label className="rango">
          Desde
          <input type="date" value={rango.desde} onChange={(e) => setRango({ ...rango, desde: e.target.value })} />
        </label>
        <label className="rango">
          Hasta
          <input type="date" value={rango.hasta} onChange={(e) => setRango({ ...rango, hasta: e.target.value })} />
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

      <p className="gris chico plano_ayuda">
        Arrastrá sobre días libres para cargar una reserva. Arrastrá una reserva para mudarla de unidad
        o de fechas, o tirá de sus bordes para cambiar la llegada o la salida.
      </p>

      {recortado && (
        <p className="aviso">
          El plano muestra como máximo {MAX_DIAS} días. Acortá el rango para ver el resto.
        </p>
      )}

      <div className="plano_scroll">
        <div className={`plano_grilla ${arrastre?.activo ? "arrastrando" : ""}`} style={{ "--dias": dias.length }}>
          {/* encabezado de fechas */}
          <div className="celda_nombre encabezado" />
          {dias.map((d, i) => (
            <div key={i} className={`celda_dia encabezado ${[0, 6].includes(d.getDay()) ? "finde" : ""} ${iso(d) === hoy ? "es_hoy" : ""}`}>
              <small>{DIAS[d.getDay()]}</small>
              {d.getDate()}
              {(d.getDate() === 1 || i === 0) && <em>{MESES[d.getMonth()]}</em>}
            </div>
          ))}

          {datos.complejos.map((c) => {
            const plegado = plegados.includes(c.id);
            return (
              <Grupo key={c.id} complejo={c} dias={dias} hoy={hoy} plegado={plegado} plegar={() => plegar(c.id)}
                     reservas={datos.reservas} indice={indice} porGrupo={porGrupo}
                     resaltado={grupoResaltado} resaltar={setGrupoResaltado}
                     arrastre={arrastre} fantasma={fantasma}
                     empezarCrear={empezarCrear} empezarBarra={empezarBarra}
                     abrirReserva={abrirReserva} setTip={setTip} />
            );
          })}
        </div>
      </div>

      {tip && !arrastre && <Tooltip {...tip} hermanas={(porGrupo[tip.r.grupo_id] || []).filter((x) => x.id !== tip.r.id)} />}
    </div>
  );
}

function Grupo({ complejo, dias, hoy, reservas, plegado, plegar, ...resto }) {
  const ids = new Set(complejo.deptos.map((d) => d.id));
  const ocupadosHoy = new Set(
    reservas.filter((r) => ids.has(r.depto_id) && r.llegada <= hoy && r.salida > hoy).map((r) => r.depto_id)
  ).size;
  return (
    <>
      <button type="button" className={`fila_complejo ${plegado ? "plegado" : ""}`} onClick={plegar}
              style={{ gridColumn: `1 / span ${dias.length + 1}` }}
              title={plegado ? "Mostrar las unidades" : "Ocultar las unidades"}>
        <span className="flecha">{plegado ? "▸" : "▾"}</span>
        {complejo.nombre} · {complejo.ubicacion}
        <span className="cuenta">{ocupadosHoy}/{complejo.deptos.length} ocupados hoy</span>
      </button>
      {!plegado && complejo.deptos.map((d) => (
        <FilaDepto key={d.id} depto={d} dias={dias} hoy={hoy}
                   reservas={reservas.filter((r) => r.depto_id === d.id)} {...resto} />
      ))}
    </>
  );
}

function FilaDepto({ depto, dias, hoy, reservas, indice, porGrupo, resaltado, resaltar,
                     arrastre, fantasma, empezarCrear, empezarBarra, abrirReserva, setTip }) {
  const n = dias.length;
  // noches ocupadas de esta unidad (índices de día dentro del rango)
  const ocupadas = new Set();
  for (const r of reservas) {
    for (let i = Math.max(indice(r.llegada), 0); i < Math.min(indice(r.salida), n); i++) ocupadas.add(i);
  }
  // una barra va de la tarde del día de llegada a la mañana del de salida:
  // así se ve el recambio cuando uno se va y otro llega el mismo día
  const posicion = (ini, fin) => {
    const izq = Math.max(ini + 0.5, 0);
    const der = Math.min(fin + 0.5, n);
    return { izq, der, cortaIzq: ini + 0.5 < 0, cortaDer: fin + 0.5 > n };
  };
  const estilo = ({ izq, der }) => ({
    left: `${(izq / n) * 100}%`,
    width: `calc(${((der - izq) / n) * 100}% - 1px)`,
  });
  const verFantasma = fantasma && fantasma.depto_id === depto.id;

  return (
    <>
      <div className="celda_nombre" title={[depto.tipologia, depto.camas, depto.capacidad && `${depto.capacidad} pax`].filter(Boolean).join(" · ")}>
        {depto.nombre}
        {!depto.vendible && <small className="gris no_se_vende">no se vende</small>}
      </div>
      <div className="fila_celdas" style={{ gridColumn: `2 / span ${n}` }}>
        {dias.map((dia, i) => (
          <div
            key={i}
            data-depto={depto.id}
            data-dia={i}
            className={`celda_dia ${[0, 6].includes(dia.getDay()) ? "finde" : ""} ${iso(dia) === hoy ? "es_hoy" : ""}`}
            onPointerDown={ocupadas.has(i) ? undefined : (e) => empezarCrear(e, depto, i, ocupadas)}
            title={ocupadas.has(i) ? undefined : `${depto.nombre} — ${fecha(iso(dia))}: arrastrá para elegir las noches`}
          />
        ))}

        {reservas.map((r) => {
          const ini = indice(r.llegada);
          const fin = indice(r.salida);
          if (fin + 0.5 <= 0 || ini + 0.5 >= n) return null;
          const pos = posicion(ini, fin);
          const ocup = TIPOS_OCUPACION[r.tipo];
          const color = ocup ? ocup.color : (ESTADOS[r.estado]?.color || "#666");
          const texto = ocup
            ? (r.notas || ocup.nombre)
            : `R${r.numero || r.id} · ${r.huesped}${r.empresa ? ` (${r.empresa})` : ""}`;
          const hermanas = (porGrupo[r.grupo_id] || []).length > 1;
          const enArrastre = arrastre?.activo && arrastre.r?.id === r.id;
          return (
            <div
              key={r.id}
              role="button"
              tabIndex={0}
              className={[
                "barra_reserva",
                hermanas && resaltado === r.grupo_id ? "resaltada" : "",
                enArrastre ? "origen_arrastre" : "",
                pos.cortaIzq ? "corta_izq" : "",
                pos.cortaDer ? "corta_der" : "",
              ].join(" ")}
              style={{ ...estilo(pos), background: color }}
              onPointerDown={(e) => empezarBarra(e, r, "mover")}
              onMouseEnter={(e) => {
                resaltar(r.grupo_id);
                setTip({ r, x: e.clientX, y: e.clientY });
              }}
              onMouseMove={(e) => setTip({ r, x: e.clientX, y: e.clientY })}
              onMouseLeave={() => {
                resaltar(null);
                setTip(null);
              }}
              onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && abrirReserva(r)}
            >
              {!pos.cortaIzq && (
                <span className="tirador izq" title="Cambiar la llegada"
                      onPointerDown={(e) => empezarBarra(e, r, "inicio")} />
              )}
              <span className="texto">{texto}</span>
              {!pos.cortaDer && (
                <span className="tirador der" title="Cambiar la salida"
                      onPointerDown={(e) => empezarBarra(e, r, "fin")} />
              )}
            </div>
          );
        })}

        {verFantasma && (() => {
          const pos = fantasma.crear
            ? { izq: Math.max(fantasma.ini, 0), der: Math.min(fantasma.fin, n) } // al crear se marcan noches enteras
            : posicion(fantasma.ini, fantasma.fin);
          const nn = fantasma.fin - fantasma.ini;
          return (
            <div className={`fantasma ${fantasma.ok ? "" : "choca"} ${fantasma.crear ? "crear" : ""}`} style={estilo(pos)}>
              <span className="etiqueta">{fecha(fantasma.llegada)} → {fecha(fantasma.salida)} · {noches(nn)}</span>
            </div>
          );
        })()}
      </div>
    </>
  );
}

/** Detalle de la reserva al pasar el mouse por su barra. */
function Tooltip({ r, x, y, hermanas }) {
  const ocup = TIPOS_OCUPACION[r.tipo];
  const nn = Math.round((new Date(r.salida + "T12:00:00") - new Date(r.llegada + "T12:00:00")) / DIA_MS);
  // que no se salga de la pantalla por la derecha ni por abajo
  const izq = Math.min(x + 14, window.innerWidth - 300);
  const arriba = y + 220 > window.innerHeight ? y - 210 : y + 16;
  // va directo al body: un contenedor con transform correría la posición fija
  return createPortal(
    <div className="tooltip_plano" style={{ left: izq, top: arriba }}>
      <b>{ocup ? ocup.nombre : `R${r.numero || r.id} · ${r.huesped}`}</b>
      {r.empresa && <span>{r.empresa}</span>}
      <span>{r.complejo} · {r.depto}</span>
      <span>{fecha(r.llegada)} → {fecha(r.salida)} · {noches(nn)}</span>
      {!ocup && (
        <>
          <span>
            {r.adultos} adulto{r.adultos === 1 ? "" : "s"}
            {Number(r.menores) > 0 && ` + ${r.menores} menor${r.menores === 1 ? "" : "es"}`}
            {r.origen && ` · ${r.origen}`}
          </span>
          <span>
            <i className="chip_mini" style={{ background: ESTADOS[r.estado]?.color }} /> {ESTADOS[r.estado]?.nombre}
            {" · "}tarifa {plata(r.tarifa_total, r.moneda)}
            {r.saldo > 0 ? <b className="rojo"> · debe {plata(r.saldo, r.moneda)}</b> : <b className="verde"> · pagada</b>}
          </span>
        </>
      )}
      {hermanas.length > 0 && (
        <span className="gris">Misma reserva: {hermanas.map((h) => `${h.complejo} · ${h.depto}`).join(", ")}</span>
      )}
      {r.notas && <span className="gris notas">{r.notas.length > 120 ? r.notas.slice(0, 120) + "…" : r.notas}</span>}
    </div>,
    document.body
  );
}
