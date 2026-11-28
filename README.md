# Punta Norte Deptos

Web y CRM de **Punta Norte Deptos**, departamentos en Playas Doradas,
Sierra Grande, Río Negro. Turismo, familias y estadías corporativas.

Dominio: **puntanortedeptos.com**

## Complejos y unidades

| Complejo | Unidades vendibles | Notas |
|---|---|---|
| Carmela | 6 | Frente al mar. Son 7 unidades; la Depa 04 es de uso interno |
| El Descanso | 11 | A 50 m de Carmela, perfil familiar |
| Centro de Playa | 2 | Sobre la avenida principal. Nombres provisorios |

Las Grutas se gestiona en el CRM pero **no se publica**: está pendiente de
autorización de Dirección (`publicado: false` en `src/data/complejos.js`).

## Comandos

```bash
npm install
npm run dev      # web y panel (puerto 4321)
npm run crm      # backend del CRM (puerto 8091) — en otra terminal
npm run build    # build de producción en dist/
npm run preview  # previsualizar el build
```

El panel está en `/admin`. En desarrollo Astro proxea `/api/admin` al
backend; en el VPS eso lo hace nginx.

## Dónde se edita cada cosa

- **`src/data/complejos.js`** — complejos, unidades, camas, capacidad y
  **tarifas**. Las tarifas se cargan en neto y el precio final con IVA se
  calcula solo. Es el único lugar donde tocar precios.
- **`src/data/site.js`** — nombre, dominio, WhatsApp, email, Instagram y el
  mensaje estándar de respuesta a consultas.
- **`crm/db.py`** — inventario inicial del CRM y usuarios.

## Pendientes

- Email real de contacto y URL de Instagram (`src/data/site.js`).
- Fotos de Centro de Playa (no hay ninguna) y más fotos de Carmela (hay 2).
- Fichas técnicas por unidad, políticas de pago y cancelación, condiciones
  para mascotas, y contenido de Gastronomía.
- Secciones todavía no construidas: Destino, Gastronomía, Promociones y
  galerías por unidad.
- Configuración de deploy en el VPS.
