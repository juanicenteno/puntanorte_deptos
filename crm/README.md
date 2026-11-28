# CRM Punta Norte

Backend del panel `/admin` de la web. FastAPI + SQLite, sin más dependencias.
El CRM es la fuente de verdad de las reservas de los 22 departamentos:
valida que no se superpongan reservas en el mismo depto.

## Correr en desarrollo

Terminal 1 (backend):

```bash
cd crm
pip install -r requirements.txt
python -m uvicorn app:app --port 8091 --reload
```

Terminal 2 (web + panel):

```bash
npm run dev
```

Panel: http://localhost:4321/admin — usuario inicial `admin` / `puntanorte`
(**cambiar la clave**; el backend tiene `POST /api/admin/mi-clave`).

En dev, Astro proxea `/api/admin` al puerto 8091 (ver `astro.config.mjs`).
En el VPS eso lo hace nginx, igual que en ayres_dorados.

## Datos

- SQLite en `crm/data/crm.db` (ignorado por git — hacer backup en el VPS).
- Seed inicial: 3 complejos y 22 deptos ("Depto 1..n" — renombrar con los
  nombres reales directamente en la tabla `departamentos`).
- Tipos de ocupación: `reserva` (estado `sin_sena` = pendiente de pago,
  `con_sena`, `cancelada`), `bloqueo`, `interna`, `mantenimiento`.
  "Disponible" es la ausencia de fila.
- Roles: `admin` (todo, incluidos usuarios e historial) y `operador`.

## Planilla de ocupación (Google Sheets)

`generar_planilla.py` arma el .xlsx desde el inventario del CRM:

```bash
python generar_planilla.py   # -> ../planilla-ocupacion-punta-norte.xlsx
```

`sheets.py` sincroniza las reservas hacia la hoja `LOG_RESERVAS` de la
planilla. **Va en un solo sentido**: el CRM escribe, la planilla nunca
escribe en el CRM. Se dispara sola al crear, editar, cancelar o cobrar,
en segundo plano: si Google falla, la reserva se guarda igual y queda un
aviso en el log.

```bash
python sheets.py probar        # diagnostica la conexión
python sheets.py sincronizar   # vuelca todas las reservas de una
```

Requisitos en Google:

1. La planilla tiene que ser **Hoja de cálculo de Google**, no un `.xlsx`
   subido (si no, la API devuelve "must not be an Office file").
2. Compartida como **Editor** con el email de la cuenta de servicio.
3. **Google Sheets API** habilitada en el proyecto de Google Cloud.

El JSON de la cuenta de servicio va en `crm/credenciales/` (ignorado por
git) y se referencia desde el `.env` de la raíz.

## Pendiente (próximas fases)

- Buscador de disponibilidad público y voucher descargable.
- Resumen diario y alertas por email (scheduler en este mismo backend).
- Reportes de ocupación e ingresos.
- Deploy: systemd + nginx en el VPS.
