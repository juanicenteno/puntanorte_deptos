// ════════════════════════════════════════════════════════════════════
// DATOS DEL SITIO
// ════════════════════════════════════════════════════════════════════
export const SITE = {
  name: 'Punta Norte Deptos',
  legalName: 'Punta Norte Deptos',
  tagline: 'Tu lugar en la costa patagónica',
  description:
    'Departamentos equipados en Playas Doradas, Río Negro. Estadías corporativas para ' +
    'empresas y contratistas, vacaciones en familia y escapadas en pareja. Consultá ' +
    'disponibilidad y tarifas.',
  url: 'https://puntanortedeptos.com',

  whatsapp: '5493764804006',
  whatsappDisplay: '+54 9 3764 80-4006',

  // TODO: confirmar la casilla real (el dominio ya es puntanortedeptos.com)
  email: 'reservas@puntanortedeptos.com',

  // TODO: pedir la URL del perfil de Instagram
  instagram: '',

  // Horarios y política tomados del voucher vigente del grupo.
  // TODO: que Dirección confirme que aplican igual a Punta Norte.
  politicas: {
    checkIn: '14:00',
    checkOut: '10:00',
    cancelacion:
      'Cancelación flexible: permite cambios hasta 48 horas antes del check-in.',
    // La política de pago (anticipo, saldo, medios) todavía no está definida.
    pago: '',
  },

  // Mensaje estándar de respuesta a consultas (informe operativo, sección 12)
  mensajeConsulta:
    '¡Hola! Muchas gracias por comunicarte con Punta Norte Deptos. Para ofrecerte la ' +
    'mejor alternativa en Playas Doradas, ¿podrías indicarnos fecha de ingreso y egreso, ' +
    'cantidad de adultos y menores, si viajan por turismo o trabajo y si tienen algún ' +
    'requerimiento especial? Te compartiremos opciones, fotos, tarifas y disponibilidad.',

  // Web3Forms: la access key vive en .env (PUBLIC_WEB3FORMS_ACCESS_KEY)
  web3forms: {
    accessKey: import.meta.env.PUBLIC_WEB3FORMS_ACCESS_KEY,
  },
};
