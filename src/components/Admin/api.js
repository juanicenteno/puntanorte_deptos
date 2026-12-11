const BASE = "/api/admin";

// La indicación de la terminal solo sirve en desarrollo: en producción el
// que lo lee no tiene consola, necesita saber que reintente o avise.
const SIN_BACKEND = import.meta.env.DEV
  ? "No hay conexión con el servidor del CRM. Abrí otra terminal y corré: npm run crm"
  : "El CRM no está respondiendo. Probá de nuevo en un minuto; si sigue igual, avisá al administrador.";

export async function api(ruta, opciones = {}) {
  let r;
  try {
    r = await fetch(BASE + ruta, {
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      ...opciones,
    });
  } catch {
    throw new Error(SIN_BACKEND); // el backend no está levantado
  }
  if (r.status === 401) throw new Error("SESION");
  if (!r.ok) {
    const datos = await r.json().catch(() => ({}));
    // 500 sin cuerpo JSON = el proxy no pudo hablar con el backend
    if (!datos.detail && r.status >= 500) throw new Error(SIN_BACKEND);
    throw new Error(datos.detail || `Error ${r.status}`);
  }
  return r.json();
}

export const iso = (d) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

export const fecha = (isoStr) => {
  if (!isoStr) return "";
  const [a, m, d] = isoStr.slice(0, 10).split("-");
  return `${d}/${m}${a !== String(new Date().getFullYear()) ? "/" + a.slice(2) : ""}`;
};

export const plata = (n, moneda = "ARS") =>
  `${moneda === "USD" ? "US$" : "$"} ${Math.round(n).toLocaleString("es-AR")}`;

/** Junta en una sola fila las unidades de una misma reserva (mismo grupo_id).
 *  La fila muestra la primera llegada y la última salida del grupo. Las
 *  unidades quitadas de una reserva que sigue activa no suman. */
export function agrupar(lista) {
  const grupos = new Map();
  for (const r of lista) {
    const clave = r.grupo_id || `r${r.id}`;
    if (!grupos.has(clave)) grupos.set(clave, []);
    grupos.get(clave).push(r);
  }
  return [...grupos.values()].map((filas) => {
    const activas = filas.filter((r) => r.estado !== "cancelada");
    const usar = activas.length ? activas : filas;
    const base = usar.reduce((a, b) => (b.id < a.id ? b : a));
    const complejos = [...new Set(usar.map((r) => r.complejo))];
    return {
      ...base,
      id: base.numero || Math.min(...filas.map((r) => r.id)),
      estado: activas.length ? base.estado : "cancelada",
      // por qué se canceló (las unidades quitadas antes no cuentan)
      cancel_motivo: activas.length
        ? ""
        : filas.find((r) => r.cancel_motivo && r.cancel_motivo !== "quitada")?.cancel_motivo || "",
      llegada: usar.reduce((m, r) => (r.llegada < m ? r.llegada : m), usar[0].llegada),
      salida: usar.reduce((m, r) => (r.salida > m ? r.salida : m), usar[0].salida),
      unidades: usar,
      deptos: usar.map((r) => (complejos.length > 1 ? `${r.complejo} · ${r.depto}` : r.depto)),
      complejos,
      // total = estadía + consumos (los consumos de unidades quitadas también se mudan)
      tarifa_total: round2(usar.reduce((s, r) => s + r.tarifa_total, 0) + filas.reduce((s, r) => s + (r.consumos || 0), 0)),
      // los pagos de unidades quitadas se mudan a otra del grupo, así que se suman todas
      pagado: round2(filas.reduce((s, r) => s + r.pagado, 0)),
      saldo: round2(
        usar.reduce((s, r) => s + r.tarifa_total, 0) +
        filas.reduce((s, r) => s + (r.consumos || 0) - r.pagado, 0)
      ),
    };
  });
}

const round2 = (n) => Math.round(n * 100) / 100;

/** "Carmela · Depa 01", "Carmela · 3 deptos" o "Carmela + El Descanso · 3 deptos". */
export const textoDeptos = (r) =>
  r.unidades?.length > 1
    ? `${(r.complejos || [r.complejo]).join(" + ")} · ${r.unidades.length} deptos`
    : `${r.complejo} · ${r.depto}`;

/** Tipos de ocupación que no son una venta (ocupan la unidad igual). */
export const TIPOS_OCUPACION = {
  bloqueo: { nombre: "Bloqueo", color: "#8a8a8a" },
  interna: { nombre: "Ocupación interna", color: "#6b5a8a" },
  mantenimiento: { nombre: "Mantenimiento", color: "#8a6f4d" },
};

export const ESTADOS = {
  sin_sena: { nombre: "Sin seña", color: "#e8a13c" },
  con_sena: { nombre: "Con seña", color: "#3f9960" },
  cancelada: { nombre: "Cancelada", color: "#999" },
};

/** Por qué se cayó una reserva (mismas claves que MOTIVOS_CANCELACION en app.py). */
export const MOTIVOS_CANCELACION = {
  pasajero: "Canceló el pasajero",
  sin_respuesta: "Sin respuesta / no pagó la seña",
  no_show: "No se presentó (no-show)",
  error: "Error de carga",
  otro: "Otro motivo",
};

/** Etiqueta corta para la lista: "No-show" se distingue de una cancelación común. */
export const textoCancelada = (motivo) => (motivo === "no_show" ? "No-show" : "Cancelada");

export const noches = (n) => `${n} ${n === 1 ? "noche" : "noches"}`;
