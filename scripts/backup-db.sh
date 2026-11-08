#!/usr/bin/env bash
#
# Dump the Verba database to a timestamped gzip file and drop old ones.
#
# pg_dump runs INSIDE the container on purpose:
#   - the client version always matches the server, so no version-mismatch refusal
#   - the password is already in the container's environment, so it never reaches
#     the host process list, this script, or the crontab
#
# Install (on the VM, once):
#   crontab -e
#   0 3 * * * /home/ubuntu/verba/scripts/backup-db.sh >> /home/ubuntu/verba-backup.log 2>&1
#
# Restore (and do it once before you need to, on a scratch database):
#   gunzip -c verba-YYYYmmdd-HHMMSS.sql.gz \
#     | docker exec -i verba_db psql -U verba_dev -d verba
# The dump is --clean --if-exists, so it drops what it is about to recreate.
set -euo pipefail

CONTAINER="${VERBA_DB_CONTAINER:-verba_db}"
DB_USER="${VERBA_DB_USER:-verba_dev}"
DB_NAME="${VERBA_DB_NAME:-verba}"
# Outside the project directory by default: a backup that lives next to the thing
# it protects dies with it.
DIR="${VERBA_BACKUP_DIR:-$HOME/verba-backups}"
KEEP_DAYS="${VERBA_BACKUP_KEEP_DAYS:-7}"
MIN_BYTES="${VERBA_BACKUP_MIN_BYTES:-1000}"

mkdir -p "$DIR"
OUT="$DIR/verba-$(date +%Y%m%d-%H%M%S).sql.gz"

# Any exit before the last line is a failed backup, so delete the partial file.
# Without this, `set -e` aborts the moment pg_dump fails and jumps straight past
# the checks below, leaving ~20 bytes of gzip header sitting in the directory
# looking exactly like a real backup. Measured: that is what happened.
trap 'rm -f "$OUT"' EXIT

docker exec "$CONTAINER" sh -c \
  "PGPASSWORD=\"\$POSTGRES_PASSWORD\" pg_dump -U '$DB_USER' --clean --if-exists '$DB_NAME'" \
  | gzip > "$OUT"

# A truncated or empty dump is worse than no dump: it looks like a backup and
# restores to nothing. Fail loudly and remove it rather than keep the illusion.
if ! gzip -t "$OUT" 2>/dev/null; then
  echo "backup is not valid gzip, removing: $OUT" >&2
  rm -f "$OUT"
  exit 1
fi
SIZE=$(wc -c < "$OUT" | tr -d ' ')
if [ "$SIZE" -lt "$MIN_BYTES" ]; then
  echo "backup is only $SIZE bytes (expected > $MIN_BYTES), removing: $OUT" >&2
  rm -f "$OUT"
  exit 1
fi

find "$DIR" -name 'verba-*.sql.gz' -type f -mtime +"$KEEP_DAYS" -delete

trap - EXIT
echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) ok $OUT ($SIZE bytes)"
