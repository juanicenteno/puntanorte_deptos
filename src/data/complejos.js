// ════════════════════════════════════════════════════════════════════
// COMPLEJOS, UNIDADES Y TARIFAS — fuente única de datos de la web.
//
// Reglas de negocio:
//  · Las tarifas se cargan en NETO; el precio final con IVA se calcula.
//    Al público SIEMPRE se muestra el final (ver `precioFinal`).
//  · El precio es por DEPARTAMENTO por noche, nunca por persona.
//  · `publicado: false` saca al complejo de toda la web (menú, home,
//    footer, formulario, sitemap) sin borrar sus datos.
//  · `vendible: false` deja la unidad fuera de la venta (uso interno).
// ════════════════════════════════════════════════════════════════════

export const IVA = 0.21;

export const LEYENDA_TARIFAS =
  'Tarifas en pesos argentinos, por departamento por noche, IVA incluido. ' +
  'Solo alojamiento, sujetas a disponibilidad y condiciones de reserva.';

/** Precio final con IVA a partir del neto. */
export const conIva = (neto) => Math.round(neto * (1 + IVA));

/** Formato de moneda argentino: 169400 -> "$169.400" */
export const precio = (n) => `$${Math.round(n).toLocaleString('es-AR')}`;

export const COMPLEJOS = [
  {
    slug: 'carmela',
    nombre: 'Carmela',
    publicado: true,
    ubicacion: 'Playas Doradas',
    localidad: 'Sierra Grande, Río Negro',
    resumen:
      'Confort y privacidad frente al mar. Departamentos de uno y dos dormitorios ' +
      'con patios, parrillas y estacionamiento privado.',
    descripcion:
      'Carmela está frente al mar, en Playas Doradas. Es nuestra categoría superior: ' +
      'departamentos de uno y dos dormitorios con patio propio, parrilla individual y ' +
      'estacionamiento privado. A 50 metros está El Descanso, así que los grupos grandes ' +
      'pueden repartirse entre los dos complejos sin alejarse.',
    destacados: [
      'Frente al mar',
      'Patios con parrilla individual',
      'Estacionamiento privado',
      'Admite mascotas (condiciones a confirmar)',
    ],
    direccion: 'Av. Vito Dumas, Playas Doradas, Río Negro',
    // Punto exacto: el link resuelve a un lugar llamado "Carmela" en Maps.
    coords: '-41.6231393,-65.0252525',
    mapsUrl: 'https://maps.app.goo.gl/4nC6gWkS8cob7xKYA',
    mapsQuery: 'Playas Doradas, Río Negro, Argentina',
    imagen: '/img/carmela/vista-al-mar.jpg',
    galeria: [
      '/img/carmela/vista-al-mar.jpg',
      '/img/carmela/jardin-al-mar.jpg',
      '/img/carmela/complejo.jpg',
      '/img/carmela/living-comedor.jpg',
      '/img/carmela/living-cocina.jpg',
      '/img/carmela/comedor.jpg',
      '/img/carmela/dormitorio.jpg',
      '/img/carmela/dormitorio-tres-camas.jpg',
      '/img/carmela/parrilla.jpg',
      '/img/carmela/bano-vanitory.jpg',
      '/img/carmela/bano-banera.jpg',
      '/img/carmela/bano.jpg',
    ],
    tipologias: [
      { id: '1-dorm', nombre: '1 dormitorio', neto: 165750 },
      { id: '2-dorm', nombre: '2 dormitorios', neto: 187000 },
    ],
    unidades: [
      { nombre: 'Depa 01', tipo: '1 dormitorio', tipologia: '1-dorm', camas: '1 matrimonial + 2 sillones', pax: 4, vendible: true },
      { nombre: 'Depa 02', tipo: '1 dormitorio', tipologia: '1-dorm', camas: '1 matrimonial + 2 sillones', pax: 4, vendible: true },
      { nombre: 'Depa 03', tipo: '1 dormitorio', tipologia: '1-dorm', camas: '1 matrimonial + 2 sillones', pax: 4, vendible: true },
      { nombre: 'Depa 04', tipo: '2 dormitorios', tipologia: '2-dorm', camas: '', pax: null, vendible: false, nota: 'Uso interno' },
      { nombre: 'Depa 05', tipo: '2 dormitorios', tipologia: '2-dorm', camas: '1 matrimonial + 3 individuales + 1 sillón', pax: 6, vendible: true },
      { nombre: 'Depa 06', tipo: '2 dormitorios', tipologia: '2-dorm', camas: '2 matrimoniales + 1 sillón', pax: 5, vendible: true },
      { nombre: 'Depa 07', tipo: '2 dormitorios', tipologia: '2-dorm', camas: '1 matrimonial + 2 individuales', pax: 4, vendible: true },
    ],
  },

  {
    slug: 'el-descanso',
    nombre: 'El Descanso',
    publicado: true,
    ubicacion: 'Playas Doradas',
    localidad: 'Sierra Grande, Río Negro',
    resumen:
      'Disfrutá tus vacaciones con la comodidad de sentirte en casa. Monoambientes y ' +
      'departamentos de dos dormitorios para parejas, familias y pequeños grupos.',
    descripcion:
      'El Descanso está cerca del mar, a 50 metros de Carmela, con un perfil pensado para ' +
      'familias. Son once unidades entre monoambientes y departamentos de dos dormitorios, ' +
      'equipadas para estadías de vacaciones o de trabajo. Es el complejo con más capacidad ' +
      'de todos, así que es la primera opción para grupos.',
    destacados: [
      'Cerca del mar',
      'A 50 m de Carmela',
      'Perfil familiar',
      'Once unidades, la mayor capacidad',
    ],
    direccion: 'Av. Prefectura Naval Argentina, Playas Doradas, Río Negro',
    // APROXIMADO: el link apunta a la avenida entera, no a un punto. Esto es
    // el centro del mapa de ese link. Para que quede exacto hace falta un
    // link nuevo: en Maps, clic derecho sobre el complejo > "¿Qué hay aquí?"
    // y compartir ese punto.
    coords: '-41.6220789,-65.0251978',
    mapsUrl: 'https://maps.app.goo.gl/CLXFZnuaSmj6ThYu6',
    mapsQuery: 'Playas Doradas, Río Negro, Argentina',
    imagen: '/img/descanso/depa-09-balcon.webp',
    // Mezcla de apaisadas y verticales: la galería las muestra con su
    // proporción real, sin recortarlas.
    galeria: [
      '/img/descanso/depa-09-balcon.webp',
      '/img/descanso/depa-09-vista.webp',
      '/img/descanso/depa-10-ambiente.webp',
      '/img/descanso/depa-08-living.webp',
      '/img/descanso/mono-04-ambiente.webp',
      '/img/descanso/depa-09-dormitorio.webp',
      '/img/descanso/depa-10-cocina.webp',
      '/img/descanso/mono-04-camas.webp',
      '/img/descanso/depa-08-vista.webp',
      '/img/descanso/depa-10-dormitorio.webp',
      '/img/descanso/mono-05-ambiente.webp',
      '/img/descanso/depa-08-bano.webp',
    ],
    tipologias: [
      { id: 'mono', nombre: 'Monoambiente', neto: 153000 },
      { id: '2-dorm', nombre: '2 dormitorios', neto: 165750 },
    ],
    unidades: [
      { nombre: 'Mono 01', tipo: 'Monoambiente', tipologia: 'mono', camas: '3 individuales', pax: 3, vendible: true },
      { nombre: 'Mono 02', tipo: 'Monoambiente', tipologia: 'mono', camas: '1 matrimonial + 1 individual', pax: 3, vendible: true },
      { nombre: 'Mono 03', tipo: 'Monoambiente', tipologia: 'mono', camas: '1 matrimonial', pax: 2, vendible: true },
      { nombre: 'Mono 04', tipo: 'Monoambiente', tipologia: 'mono', camas: '1 matrimonial + 1 individual', pax: 3, vendible: true,
        fotos: ['/img/descanso/mono-04-ambiente.webp', '/img/descanso/mono-04-camas.webp', '/img/descanso/mono-04-vista.webp', '/img/descanso/mono-04-bano.webp'] },
      { nombre: 'Mono 05', tipo: 'Monoambiente', tipologia: 'mono', camas: '1 matrimonial + 1 individual', pax: 3, vendible: true,
        fotos: ['/img/descanso/mono-05-ambiente.webp', '/img/descanso/mono-05-bano.webp'] },
      { nombre: 'Mono 06', tipo: 'Monoambiente', tipologia: 'mono', camas: '1 matrimonial + 1 individual', pax: 3, vendible: true,
        fotos: ['/img/descanso/mono-06-ambiente.webp', '/img/descanso/mono-06-bano.webp', '/img/descanso/mono-06-detalle.webp'] },
      { nombre: 'Mono 07', tipo: 'Monoambiente amplio', tipologia: 'mono', camas: '1 matrimonial + 3 individuales', pax: 5, vendible: true },
      { nombre: 'Depa 08', tipo: '2 dormitorios', tipologia: '2-dorm', camas: '1 matrimonial + 1 individual', pax: 3, vendible: true,
        fotos: ['/img/descanso/depa-08-vista.webp', '/img/descanso/depa-08-living.webp', '/img/descanso/depa-08-dormitorio.webp', '/img/descanso/depa-08-cocina.webp', '/img/descanso/depa-08-bano.webp'] },
      { nombre: 'Depa 09', tipo: '2 dormitorios', tipologia: '2-dorm', camas: '1 matrimonial + 2 individuales', pax: 4, vendible: true,
        fotos: ['/img/descanso/depa-09-vista.webp', '/img/descanso/depa-09-dormitorio.webp', '/img/descanso/depa-09-dos-camas.webp', '/img/descanso/depa-09-balcon.webp'] },
      { nombre: 'Depa 10', tipo: '2 dormitorios', tipologia: '2-dorm', camas: '1 matrimonial + 2 individuales', pax: 4, vendible: true,
        fotos: ['/img/descanso/depa-10-ambiente.webp', '/img/descanso/depa-10-cocina.webp', '/img/descanso/depa-10-dormitorio.webp', '/img/descanso/depa-10-bano.webp'] },
      { nombre: 'Mono 11', tipo: 'Monoambiente amplio', tipologia: 'mono', camas: '1 matrimonial + 2 individuales', pax: 4, vendible: true },
    ],
  },

  {
    slug: 'centro-de-playa',
    nombre: 'Centro de Playa',
    publicado: true,
    ubicacion: 'Playas Doradas',
    localidad: 'Sierra Grande, Río Negro',
    resumen:
      'Comodidad e independencia en una ubicación céntrica. Departamentos para una o dos ' +
      'personas sobre la avenida principal.',
    descripcion:
      'Centro de Playa está sobre la avenida principal de Playas Doradas, a pasos de los ' +
      'comercios. Son dos departamentos para una o dos personas, con cama matrimonial: la ' +
      'opción más práctica para una pareja o para quien viaja solo por trabajo y quiere ' +
      'tener todo cerca.',
    destacados: [
      'Sobre la avenida principal',
      'A pasos de los comercios',
      'Para una o dos personas',
      'Cama matrimonial',
    ],
    direccion: 'Quilimbay 460, R8532 Playas Doradas, Río Negro',
    // Punto exacto: el link es un pin suelto, sin lugar asociado.
    coords: '-41.6311602,-65.0286624',
    mapsQuery: 'Quilimbay 460, R8532 Playas Doradas, Río Negro, Argentina',
    mapsUrl: 'https://maps.app.goo.gl/1F85ZTrgofY8t96x5',
    imagen: '/img/centro/vista-al-mar.webp',
    galeria: [
      '/img/centro/vista-al-mar.webp',
      '/img/centro/ambiente.webp',
      '/img/centro/dormitorio.webp',
      '/img/centro/cocina.webp',
      '/img/centro/balcon.webp',
      '/img/centro/dormitorio-2.webp',
      '/img/centro/sofa-cama.webp',
      '/img/centro/cocina-2.webp',
      '/img/centro/bano.webp',
    ],
    tipologias: [
      { id: 'mono', nombre: 'Monoambiente', neto: 136000 },
      { id: '1-dorm', nombre: '1 dormitorio', neto: 136000 },
    ],
    // Nombres provisorios hasta que los confirmen los dueños
    unidades: [
      { nombre: 'Centro 01', tipo: 'Monoambiente', tipologia: 'mono', camas: '1 matrimonial', pax: 2, vendible: true },
      { nombre: 'Centro 02', tipo: '1 dormitorio', tipologia: '1-dorm', camas: '1 matrimonial', pax: 2, vendible: true },
    ],
  },

  {
    slug: 'india',
    nombre: 'India',
    publicado: true,
    ubicacion: 'Las Grutas',
    localidad: 'San Antonio Oeste, Río Negro',
    resumen:
      'Seis monoambientes amplios en Las Grutas, pensados para una familia de ' +
      'cuatro. Limpieza incluida, estadía mínima de tres noches.',
    descripcion:
      'India está en Las Grutas. Son seis monoambientes amplios, cada uno con cama ' +
      'matrimonial, sofá cama y una cama nido (sommier con otra cama abajo): entran ' +
      'cómodos una pareja y dos chicos. La limpieza está incluida; no hay desayuno. ' +
      'La estadía mínima es de tres noches.',
    destacados: [
      'Para una pareja y dos chicos',
      'Limpieza incluida',
      'Estadía mínima de 3 noches',
      'Sin desayuno',
    ],
    // condiciones propias del complejo: salen junto a la tabla de precios
    condiciones: 'Estadía mínima de 3 noches. Incluye limpieza. Sin desayuno.',
    // sin calle todavía: el punto exacto del mapa lo pasaron los dueños
    direccion: 'Las Grutas, San Antonio Oeste, Río Negro',
    coords: '-40.80674362182617,-65.08553314208984',
    mapsUrl: 'https://www.google.com/maps?q=-40.80674362182617,-65.08553314208984&z=17&hl=es',
    mapsQuery: 'Las Grutas, Río Negro, Argentina',
    imagen: '/img/india/frente.webp',
    galeria: [
      '/img/india/frente.webp',
      '/img/india/ambiente.webp',
      '/img/india/dormitorio.webp',
      '/img/india/fachada.webp',
      '/img/india/ambiente-2.webp',
      '/img/india/cama.webp',
      '/img/india/fachada-2.webp',
    ],
    tipologias: [{ id: 'mono', nombre: 'Monoambiente', neto: 110500 }],
    unidades: [1, 2, 3, 4, 5, 6].map((n) => ({
      nombre: `Mono 0${n}`,
      tipo: 'Monoambiente',
      tipologia: 'mono',
      camas: '1 matrimonial + 1 sofá cama + 1 cama nido',
      pax: 4,
      vendible: true,
    })),
  },
];

// ─── derivados ──────────────────────────────────────────────────────

/** Los únicos que se muestran en la web. */
export const COMPLEJOS_PUBLICOS = COMPLEJOS.filter((c) => c.publicado);

/** Unidades vendibles de un complejo (excluye las de uso interno). */
export const vendibles = (c) => c.unidades.filter((u) => u.vendible);

/** Tarifa final más baja del complejo. */
export const desdeFinal = (c) =>
  c.tipologias.length ? Math.min(...c.tipologias.map((t) => conIva(t.neto))) : 0;

/** Tarifa final más alta del complejo. */
export const hastaFinal = (c) =>
  c.tipologias.length ? Math.max(...c.tipologias.map((t) => conIva(t.neto))) : 0;

/**
 * Frase de tarifa del informe operativo. Si todas las tipologías valen lo
 * mismo dice "$X por departamento por noche."; si no, "Desde $X ...".
 */
export const fraseTarifa = (c) => {
  if (!c.tipologias.length) return '';
  const desde = desdeFinal(c);
  const prefijo = desde === hastaFinal(c) ? '' : 'Desde ';
  return `${prefijo}${precio(desde)} por departamento por noche.`;
};

/** Capacidad máxima entre las unidades vendibles. */
export const paxMaximo = (c) =>
  Math.max(0, ...vendibles(c).map((u) => u.pax || 0));

export const TOTAL_UNIDADES = COMPLEJOS_PUBLICOS.reduce(
  (sum, c) => sum + vendibles(c).length,
  0
);
