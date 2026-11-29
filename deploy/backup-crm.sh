#!/usr/bin/env bash
# Copia de seguridad del CRM: la base y los archivos adjuntos (facturas).
# Se instala en tu cron:
#
#   crontab -e
#   30 3 * * * /var/www/puntanorte_deptos/deploy/backup-crm.sh
#
# Guarda las últimas 30 copias en /var/www/puntanorte_deptos/backups.
set -euo pipefail

APP=/var/www/puntanorte_deptos
DESTINO="$APP/backups"
mkdir -p "$DESTINO"

FECHA=$(date +%Y%m%d-%H%M)

# .backup hace la copia en caliente, sin cortar al CRM
sqlite3 "$APP/crm/data/crm.db" ".backup '$DESTINO/crm-$FECHA.db'"
gzip -f "$DESTINO/crm-$FECHA.db"

# Los adjuntos viven como archivos sueltos: sin esto, un restore deja la
# base con facturas que ya no existen.
if [ -d "$APP/crm/data/adjuntos" ] && [ -n "$(ls -A "$APP/crm/data/adjuntos" 2>/dev/null)" ]; then
  tar -czf "$DESTINO/adjuntos-$FECHA.tar.gz" -C "$APP/crm/data" adjuntos
fi

# deja solo las 30 más nuevas de cada tipo
ls -1t "$DESTINO"/crm-*.db.gz 2>/dev/null | tail -n +31 | xargs -r rm --
ls -1t "$DESTINO"/adjuntos-*.tar.gz 2>/dev/null | tail -n +31 | xargs -r rm --

echo "Backup: $DESTINO/crm-$FECHA.db.gz"
