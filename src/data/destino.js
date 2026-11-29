// ════════════════════════════════════════════════════════════════════
// DESTINO — Playas Doradas
//
// Los datos marcados con `verificar: true` salen del informe operativo
// pero no tienen una fuente citada. Antes de dejarlos publicados conviene
// que Dirección los confirme; mientras tanto están redactados en forma
// aproximada ("en general", "suele") para no afirmar de más.
// ════════════════════════════════════════════════════════════════════

export const DESTINO = {
  nombre: 'Playas Doradas',
  localidad: 'Sierra Grande, Río Negro',

  intro:
    'Playas Doradas es un balneario tranquilo sobre el Golfo San Matías, en la ' +
    'costa atlántica de Río Negro. Es un lugar de perfil familiar: playas amplias ' +
    'de arena dorada, un mar que en general se mantiene calmo y un paseo de madera ' +
    'que recorre la costa. Todo queda cerca, así que se puede andar a pie.',

  caracteristicas: [
    {
      titulo: 'Perfil familiar',
      texto:
        'Un balneario tranquilo, sin la densidad de los centros turísticos grandes. ' +
        'Ideal para ir con chicos o para descansar de verdad.',
    },
    {
      titulo: 'Mar generalmente calmo',
      texto:
        'Las condiciones del Golfo San Matías hacen que el mar suela estar más ' +
        'tranquilo que en mar abierto, algo que se agradece con chicos.',
      verificar: true,
    },
    {
      titulo: 'Paseo de madera',
      texto:
        'Una pasarela de madera recorre la costa: el paseo clásico del balneario, ' +
        'de día y al atardecer.',
    },
    {
      titulo: 'Todo a mano',
      texto:
        'El centro y los supermercados están a cuatro o cinco cuadras de los ' +
        'complejos. No hace falta auto para el día a día.',
      verificar: true,
    },
    {
      titulo: 'Veranos templados',
      texto:
        'En temporada las máximas suelen moverse entre los 27 y los 31 grados: ' +
        'calor de playa, sin el agobio de más al norte.',
      verificar: true,
    },
    {
      titulo: 'Acceso terrestre',
      texto:
        'Se llega en auto o en micro. El desvío sale de la Ruta Nacional 3, a la ' +
        'altura de Sierra Grande.',
    },
  ],

  // "Cómo llegar". TODO: confirmar distancias y tiempos exactos con Dirección
  // antes de publicarlos; por eso acá se habla de referencias, no de números.
  comoLlegar: [
    {
      titulo: 'En auto',
      texto:
        'Por la Ruta Nacional 3 hasta Sierra Grande, y de ahí el desvío hacia la ' +
        'costa que termina en Playas Doradas. El camino está asfaltado.',
    },
    {
      titulo: 'En micro',
      texto:
        'Las líneas de larga distancia que recorren la Ruta 3 paran en Sierra ' +
        'Grande, que es la localidad cabecera. Desde ahí se completa el tramo ' +
        'hasta el balneario.',
    },
    {
      titulo: '¿Necesitás una mano?',
      texto:
        'Si venís por trabajo o con un grupo y querés coordinar la llegada, ' +
        'escribinos y te ayudamos con la logística.',
    },
  ],

  // El corredor de la zona. Las Grutas figura como lugar para visitar:
  // NO ofrecemos alojamiento ahí (pendiente de autorización de Dirección).
  corredor: {
    intro:
      'Playas Doradas es parte de un corredor costero que se recorre fácil en ' +
      'el día. Desde acá quedan cerca:',
    lugares: [
      {
        nombre: 'Sierra Grande',
        texto:
          'La localidad cabecera, con servicios, comercios y la historia minera ' +
          'de la zona.',
      },
      {
        nombre: 'Punta Colorada',
        texto:
          'Otro balneario de la costa, con sus acantilados y su puerto. Un paseo ' +
          'clásico de media jornada.',
      },
      {
        nombre: 'Las Grutas',
        texto:
          'El balneario más conocido de Río Negro, sobre el mismo golfo. Buena ' +
          'excursión de un día.',
      },
    ],
  },
};
