# Instalar Punta Norte Deptos en el VPS (Ubuntu / Debian)

Dos piezas que se despliegan distinto:

| Pieza | Qué es | Cómo corre |
|---|---|---|
| **La web** | Astro **estático**: `npm run build` deja HTML y CSS en `dist/` | nginx sirve los archivos. **No hay ningún proceso de Node corriendo.** |
| **El CRM** | FastAPI (Python) en `crm/`, escucha en `127.0.0.1:8091` | systemd, y nginx le pasa `/api/admin/` |

Por eso **no se usa PM2**: la web no necesita un proceso vivo, y el backend es
Python (systemd es lo que corresponde, y es lo que ya usás para el bot).

Puertos: el bot de Ayres Dorados usa el **8090**; este CRM usa el **8091**.
No se pisan.

---

## 1. Usuario y carpeta

```bash
sudo adduser --system --group --home /opt/punta-norte puntanorte
sudo apt update && sudo apt install -y python3-venv nginx git sqlite3
```

Node 20 o más nuevo (para compilar la web):

```bash
node -v   # si es menor a 20:
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo bash - && sudo apt install -y nodejs
```

Subir el proyecto a `/opt/punta-norte` (git clone, scp o WinSCP) y darle permisos:

```bash
sudo chown -R puntanorte:puntanorte /opt/punta-norte
cd /opt/punta-norte
```

## 2. Python y Node

```bash
sudo -u puntanorte python3 -m venv /opt/punta-norte/venv
sudo -u puntanorte /opt/punta-norte/venv/bin/pip install -r crm/requirements.txt
sudo -u puntanorte npm install
```

## 3. Claves (.env)

```bash
sudo -u puntanorte cp .env.example .env
sudo -u puntanorte nano .env
sudo chmod 600 .env
```

Completar:

- `PUBLIC_WEB3FORMS_ACCESS_KEY` — la del formulario de la web.
- `GOOGLE_SHEETS_ID` — el id de la planilla de ocupación.
- `GOOGLE_CREDENCIALES` — dejar `crm/credenciales/google-service-account.json`.

Subir el JSON de la cuenta de servicio y protegerlo:

```bash
sudo -u puntanorte mkdir -p crm/credenciales
# subir el archivo a crm/credenciales/google-service-account.json
sudo chmod 600 crm/credenciales/google-service-account.json
```

> **Ojo:** el `.env` tiene que existir **antes** de compilar. La clave de
> Web3Forms se mete dentro del JavaScript en el momento del build.

## 4. Compilar la web

```bash
sudo -u puntanorte npm run build     # deja todo en dist/
```

## 5. El CRM como servicio

```bash
sudo cp deploy/punta-norte-crm.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now punta-norte-crm
systemctl status punta-norte-crm     # tiene que decir "active (running)"
```

La primera vez crea la base y los tres usuarios con claves provisorias.
Se ven en el log:

```bash
journalctl -u punta-norte-crm -n 30
```

Probar que responde (tiene que dar 401, que significa "sin sesión"):

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8091/api/admin/me
```

## 6. nginx y el certificado

```bash
sudo cp deploy/nginx-puntanortedeptos.com.conf /etc/nginx/sites-available/puntanortedeptos.com
sudo ln -s /etc/nginx/sites-available/puntanortedeptos.com /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

Antes de esto el dominio tiene que apuntar al VPS: en el panel donde
compraste **puntanortedeptos.com**, un registro **A** a la IP del servidor
(y otro para `www`). Se propaga en minutos; verificar con
`dig +short puntanortedeptos.com`.

Después, el certificado HTTPS (gratis, se renueva solo):

```bash
sudo certbot --nginx -d puntanortedeptos.com -d www.puntanortedeptos.com
```

Certbot agrega el bloque 443 y el redirect de HTTP a HTTPS.

## 7. Probar la planilla

```bash
cd /opt/punta-norte/crm
sudo -u puntanorte /opt/punta-norte/venv/bin/python sheets.py probar
```

Tiene que decir `Conexion OK`. Si no, el mismo comando explica qué falta.

## 8. Backup de la base

La base del CRM es un archivo (`crm/data/crm.db`) y **no está en git**:
si se pierde, se pierden las reservas.

```bash
sudo chmod +x deploy/backup-crm.sh
sudo crontab -e -u puntanorte
# agregar:
30 3 * * * /opt/punta-norte/deploy/backup-crm.sh
```

Guarda las últimas 30 copias en `/opt/punta-norte/backups`. Conviene además
bajarlas de vez en cuando al disco de uno.

## 9. Primer ingreso

1. Entrar a `https://puntanortedeptos.com/admin`.
2. Usuario `paula`, `juan` o `renzo` con la clave provisoria.
3. **Que cada uno cambie su clave** apenas entre.

---

## Para actualizar después

```bash
sudo chmod +x /opt/punta-norte/deploy/actualizar.sh
sudo /opt/punta-norte/deploy/actualizar.sh
```

Baja los cambios, recompila la web y reinicia el CRM.

## Si algo falla

```bash
journalctl -u punta-norte-crm -n 50 --no-pager   # errores del CRM
sudo tail -50 /var/log/nginx/puntanortedeptos.error.log
sudo nginx -t                                    # la config de nginx
systemctl status punta-norte-crm
```

**La web anda pero el panel da error 500**: el CRM está caído.
`sudo systemctl restart punta-norte-crm`.

**No entra al panel aunque la clave esté bien**: revisar que el servicio
tenga `Environment=COOKIE_SEGURA=true` y que el sitio esté en HTTPS. Con
esa opción la cookie de sesión no viaja por HTTP.

**Las reservas no llegan a la planilla**: `python sheets.py probar` desde
`crm/`. La web y el CRM siguen funcionando igual; la planilla es un espejo.
