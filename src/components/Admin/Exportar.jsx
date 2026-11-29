/**
 * Botones de descarga. Se usan tanto en el plano como en el listado:
 * cada uno le pasa el rango de fechas y los filtros que tenga puestos.
 *
 * El Excel trae tres hojas (Resumen, Reservas y Plano de ocupación) y el
 * informe se abre en una pestaña para guardarlo como PDF desde el navegador.
 */
/** Bandeja de descarga, trazo fino: la flecha baja hacia una base abierta. */
function IconoBajar() {
  return (
    <svg
      className="icono_bajar"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.3"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M12 3.5v10.5m-4-4 4 4 4-4M4.5 17.5v3h15v-3" />
    </svg>
  );
}

export default function Exportar({ desde, hasta, canceladas = false, complejoId = 0 }) {
  const params = new URLSearchParams({ desde, hasta });
  if (canceladas) params.set("canceladas", "1");
  if (complejoId) params.set("complejo_id", String(complejoId));

  const listo = desde && hasta && hasta > desde;

  return (
    <div className="exportar">
      <a
        className={`boton_enlace ${listo ? "" : "inactivo"}`}
        href={listo ? `/api/admin/export/excel?${params}` : undefined}
        title="Descarga un Excel con el resumen, las reservas y el plano"
      >
        <IconoBajar />
        Excel
      </a>
      <a
        className={`boton_enlace ${listo ? "" : "inactivo"}`}
        href={listo ? `/api/admin/export/informe?${params}` : undefined}
        target="_blank"
        rel="noopener"
        title="Abre un informe para guardar como PDF"
      >
        <IconoBajar />
        PDF
      </a>
    </div>
  );
}
