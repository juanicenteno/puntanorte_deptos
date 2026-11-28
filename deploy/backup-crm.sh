#!/usr/bin/env bash
# Copia de seguridad de la base del CRM (SQLite).
# Se instala en el cron del usuario puntanorte:
#
#   crontab -e -u puntanorte
#   30 3 * * * /opt/punta-norte/deploy/backup-crm.sh
#
# Guarda las últimas 30 copias en /opt/punta-norte/backups.
set -euo pipefail

APP=/opt/punta-norte
DESTINO="$APP/backups"
mkdir -p "$DESTINO"

FECHA=$(date +%Y%m%d-%H%M)
# .backup hace la copia en caliente, sin cortar al CRM
sqlite3 "$APP/crm/data/crm.db" ".backup '$DESTINO/crm-$FECHA.db'"
gzip -f "$DESTINO/crm-$FECHA.db"

# deja solo las 30 más nuevas
ls -1t "$DESTINO"/crm-*.db.gz 2>/dev/null | tail -n +31 | xargs -r rm --

echo "Backup: $DESTINO/crm-$FECHA.db.gz"
