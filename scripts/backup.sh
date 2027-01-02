#!/usr/bin/env bash
# Pass Compose flags as arguments. Only ciphertext and its checksums reach disk.
set -euo pipefail
umask 077
: "${BACKUP_RECIPIENT:?Set the age recipient public key}"
command -v age >/dev/null
mkdir -p backups
target=$(mktemp -d "backups/$(date -u +%Y%m%dT%H%M%SZ).XXXXXXXX")
dump_db() {
  if [[ -n "${PGSERVICE:-}" ]]; then
    PGSSLMODE=verify-full pg_dump --dbname="service=$PGSERVICE sslmode=verify-full" -Fc
  else
    docker compose "$@" exec -T postgres sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"'
  fi
}
dump_db "$@" | age -r "$BACKUP_RECIPIENT" -o "$target/db.dump.age"
docker compose "$@" exec -T backend tar -C /artifacts --exclude=./.dev-key --exclude=./.dev-llm-key -czf - . \
  | age -r "$BACKUP_RECIPIENT" -o "$target/artifacts.tar.gz.age"
(cd "$target" && sha256sum db.dump.age artifacts.tar.gz.age > SHA256SUMS)
printf '%s\n' "$target"
