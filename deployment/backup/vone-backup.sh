#!/bin/bash
# Vishakha One nightly backup: database dump + uploaded files, kept for 14 days, with an integrity check.
# Install:   sudo install -m 750 deployment/backup/vone-backup.sh /usr/local/bin/vone-backup
# Run now:   sudo vone-backup            Restore drill (safe, uses a scratch database): sudo vone-backup --restore-test
# Settings (all optional): VONE_ENV_FILE, VONE_MEDIA_DIR, VONE_BACKUP_DIR, VONE_KEEP_DAYS, VONE_ALERT_EMAIL
set -uo pipefail
ENV_FILE="${VONE_ENV_FILE:-/srv/vishakha-one/app/.env.production}"
MEDIA="${VONE_MEDIA_DIR:-/srv/vishakha-one/app/media}"
DEST="${VONE_BACKUP_DIR:-/srv/backups/nightly}"
KEEP="${VONE_KEEP_DAYS:-14}"
STAMP="$(date +%F_%H%M)"
fail() { logger -t vone-backup "FAILED: $*"; echo "vone-backup FAILED: $*" >&2
         [ -n "${VONE_ALERT_EMAIL:-}" ] && command -v mail >/dev/null && echo "$*" | mail -s "Vishakha One backup FAILED on $(hostname)" "$VONE_ALERT_EMAIL"; exit 1; }

# database settings come from the app's env file (only PG* lines are read; nothing is printed)
[ -r "$ENV_FILE" ] || fail "cannot read $ENV_FILE"
while IFS='=' read -r k v; do case "$k" in PG*) v="${v%\"}"; v="${v#\"}"; export "$k=$v";; esac; done < "$ENV_FILE"
export PGPASSWORD="${PGPASSWORD:-}"
mkdir -p "$DEST" && chmod 700 "$DEST" || fail "cannot create $DEST"

latest_dump() { ls -1t "$DEST"/db_*.dump 2>/dev/null | head -1; }

if [ "${1:-}" = "--restore-test" ]; then
  D="$(latest_dump)"; [ -n "$D" ] || fail "no dump to test"
  pg_restore --list "$D" >/dev/null || fail "dump $D is not readable"
  SCRATCH="vone_restore_test_$$"
  if createdb -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" "$SCRATCH" 2>/dev/null; then
    pg_restore -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d "$SCRATCH" --no-owner "$D" >/dev/null 2>&1
    N=$(psql -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d "$SCRATCH" -Atc "select count(*) from information_schema.tables where table_schema='public'")
    dropdb -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" "$SCRATCH"
    [ "${N:-0}" -gt 20 ] || fail "restore drill produced only ${N:-0} tables"
    echo "Restore drill OK: $D restored into a scratch database with $N tables (scratch database removed)."
  else
    echo "Dump $D is readable (full restore skipped: this database user cannot create a scratch database)."
  fi
  logger -t vone-backup "restore test OK ($D)"; exit 0
fi

OUT="$DEST/db_$STAMP.dump"
pg_dump -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -Fc -f "$OUT" "$PGDATABASE" || fail "pg_dump failed"
[ "$(stat -c %s "$OUT")" -gt 20000 ] || fail "dump is suspiciously small ($OUT)"
pg_restore --list "$OUT" >/dev/null || fail "dump failed its integrity check"
[ -d "$MEDIA" ] && { tar -czf "$DEST/media_$STAMP.tar.gz" -C "$(dirname "$MEDIA")" "$(basename "$MEDIA")" || fail "media archive failed"; }
chmod 600 "$DEST"/*_"$STAMP".* 2>/dev/null
find "$DEST" -maxdepth 1 -type f \( -name 'db_*.dump' -o -name 'media_*.tar.gz' \) -mtime +"$KEEP" -delete
logger -t vone-backup "OK $OUT ($(du -h "$OUT" | cut -f1))"
echo "Backup OK: $OUT"
