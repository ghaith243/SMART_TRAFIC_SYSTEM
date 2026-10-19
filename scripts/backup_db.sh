#!/usr/bin/env sh
# Dumps the TimescaleDB database of the running compose stack into ./backups (custom pg_dump format).
# Restore with: docker compose exec -T timescaledb pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean < backups/<file>
set -eu
cd "$(dirname "$0")/.."
[ -f .env ] && . ./.env
USER_NAME="${POSTGRES_USER:-postgres}"
DB_NAME="${POSTGRES_DB:-traffic_db}"
mkdir -p backups
OUT="backups/${DB_NAME}_$(date +%Y%m%d_%H%M%S).dump"
docker compose exec -T timescaledb pg_dump -U "$USER_NAME" -Fc "$DB_NAME" > "$OUT"
echo "Backup written to $OUT"
