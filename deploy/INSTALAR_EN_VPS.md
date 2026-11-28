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

## ⚠️ Lo primero: nginx tiene que apuntar a `dist/`, no a la carpeta del proyecto

El proyecto vive en `/var/www/puntanorte_deptos`, pero **lo único que se
publica es la subcarpeta `dist/`**. En la config de nginx:

```nginx
root /var/www/puntanorte_deptos/dist;     # ✅ correcto
root /var/www/puntanorte_deptos;          # ❌ NUNCA
```

Si apunta a la carpeta del proyecto, quedan descargables desde internet:

- `/.env` — con la clave de Web3Forms y el id de la planilla
- `/crm/credenciales/google-service-account.json` — **la clave privada de Google**
- `/crm/data/crm.db` — la base entera con todas las reservas

Comprobalo apenas levantes el sitio. Las dos tienen que dar **404**:

```bash
curl -s -o /dev/null -w "%{http_code}\n" https://puntanortedeptos.com/.env
curl -s -o /dev/null -w "%{http_code}\n" https://puntanortedeptos.com/crm/data/crm.db
```

Si alguna devuelve **200**, cortá el sitio y arreglá el `root` antes de seguir.

---

## 1. Dependencias

El proyecto va en `/var/www/puntanorte_deptos`, con tu usuario como dueño
para poder subir archivos con FileZilla sin pelear con permisos.

```bash
sudo apt update && sudo apt install -y python3-venv nginx git sqlite3
sudo chown -R juani:juani /var/www/puntanorte_deptos
cd /var/www/puntanorte_deptos
```


Solo si vas a **compilar la web en el VPS**, hace falta Node 20 o más nuevo:

```bash
node -v   # si es menor a 20:
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo bash - && sudo apt install -y nodejs
```

## 2. Python (obligatorio) y Node (solo si compilás en el VPS)

**Python es para el CRM**, que corre siempre en el servidor:

```bash
# 1) crea un Python aislado para este proyecto, para no ensuciar el del sistema
python3 -m venv /var/www/puntanorte_deptos/venv

# 2) instala adentro lo que usa el CRM:
#    fastapi, uvicorn, gspread, google-auth y openpyxl
/var/www/puntanorte_deptos/venv/bin/pip install -r crm/requirements.txt
```

Sin esto el CRM no arranca y el panel `/admin` no funciona (la web sí).

**Node es solo para compilar la web.** Si ya subiste la carpeta `dist/` ya
compilada desde tu máquina, **saltealo**: no hace falta Node en el VPS.

```bash
npm install    # solo si vas a compilar acá
```

> Compilar en el VPS tiene una ventaja: `deploy/actualizar.sh` hace todo
> solo (baja cambios, recompila, reinicia). Si compilás en tu máquina, cada
> cambio en la web hay que volver a subir `dist/` a mano.

## 3. Claves (.env)

```bash
cp .env.example .env
nano .env
chmod 600 .env
```

Completar:

- `PUBLIC_WEB3FORMS_ACCESS_KEY` — la del formulario de la web.
- `GOOGLE_SHEETS_ID` — el id de la planilla de ocupación.
- `GOOGLE_CREDENCIALES` — dejar `crm/credenciales/google-service-account.json`.

Crear la carpeta, subir el JSON con FileZilla y dejarlo privado:

```bash
mkdir -p crm/credenciales
# ahora sí, subir el archivo con FileZilla a esa carpeta
chmod 600 crm/credenciales/google-service-account.json
```

El `chmod 600` no te molesta para nada: el archivo sigue siendo tuyo, lo
podés reemplazar por FileZilla cuando quieras. Solo evita que lo lea
cualquier otro usuario del servidor.

> **Ojo:** el `.env` tiene que existir **antes** de compilar. La clave de
> Web3Forms se mete dentro del JavaScript en el momento del build.

## 4. Compilar la web

**Si ya subiste `dist/` compilado desde tu máquina, saltá este paso.** Solo
verificá que exista y que sea el build nuevo:

```bash
ls -la /var/www/puntanorte_deptos/dist/index.html
```

Para compilar en el VPS:

```bash
npm run build     # deja todo en dist/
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
cd /var/www/puntanorte_deptos/crm
/var/www/puntanorte_deptos/venv/bin/python sheets.py probar
```

Tiene que decir `Conexion OK`. Si no, el mismo comando explica qué falta.

## 8. Backup de la base

La base del CRM es un archivo (`crm/data/crm.db`) y **no está en git**:
si se pierde, se pierden las reservas.

```bash
sudo chmod +x deploy/backup-crm.sh
sudo crontab -e -u puntanorte
# agregar:
30 3 * * * /var/www/puntanorte_deptos/deploy/backup-crm.sh
```

Guarda las últimas 30 copias en `/var/www/puntanorte_deptos/backups`. Conviene además
bajarlas de vez en cuando al disco de uno.

## 9. Primer ingreso

1. Entrar a `https://puntanortedeptos.com/admin`.
2. Usuario `paula`, `juan` o `renzo` con la clave provisoria.
3. **Que cada uno cambie su clave** apenas entre.

---

## Para actualizar después

```bash
sudo chmod +x /var/www/puntanorte_deptos/deploy/actualizar.sh
sudo /var/www/puntanorte_deptos/deploy/actualizar.sh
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

