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

/** Junta en una sola fila las reservas que se cargaron como grupo (varias unidades). */
export function agrupar(lista) {
  const mapa = new Map();
  for (const r of lista) {
    const clave = r.grupo_id || `r${r.id}`;
    const previo = mapa.get(clave);
    if (!previo) {
      mapa.set(clave, { ...r, unidades: [r], deptos: [r.depto] });
    } else {
      previo.unidades.push(r);
      previo.deptos.push(r.depto);
      previo.tarifa_total = round2(previo.tarifa_total + r.tarifa_total);
      previo.pagado = round2(previo.pagado + r.pagado);
      previo.saldo = round2(previo.saldo + r.saldo);
    }
  }
  return [...mapa.values()];
}

const round2 = (n) => Math.round(n * 100) / 100;

/** "Carmela · Depto 1" o "Carmela · 5 deptos" según el tamaño del grupo. */
export const textoDeptos = (r) =>
  r.unidades?.length > 1
    ? `${r.complejo} · ${r.unidades.length} deptos`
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
