#!/usr/bin/env bash
# Actualiza la web y el CRM en el VPS. Se corre como root:
#
#   sudo /var/www/puntanorte_deptos/deploy/actualizar.sh
#
# Los pasos que tocan archivos del proyecto corren como "juani" para no
# dejar archivos de root; el reinicio del servicio necesita root.
# Si algo falla corta ahí, antes de romper lo que ya andaba.
set -euo pipefail

APP=/var/www/puntanorte_deptos
USUARIO=juani

[ "$(id -u)" -eq 0 ] || { echo "Correlo con sudo"; exit 1; }
cd "$APP"

como_app() { sudo -u "$USUARIO" "$@"; }

echo "==> Bajando cambios"
como_app git pull --ff-only

echo "==> Dependencias de Python"
como_app "$APP/venv/bin/pip" install -q -r crm/requirements.txt

echo "==> Dependencias de Node"
como_app npm install --no-audit --no-fund

echo "==> Compilando la web"
# el .env tiene que existir: la clave de Web3Forms se mete dentro del build
test -f .env || { echo "FALTA el archivo .env"; exit 1; }
como_app npm run build
test -f dist/index.html || { echo "El build no generó dist/index.html"; exit 1; }

echo "==> Reiniciando el CRM"
systemctl restart punta-norte-crm
sleep 2
if systemctl is-active --quiet punta-norte-crm; then
  echo "    CRM activo"
else
  echo "    EL CRM NO ARRANCO. Ver: journalctl -u punta-norte-crm -n 40"
  exit 1
fi

echo "==> Listo. https://puntanortedeptos.com"
