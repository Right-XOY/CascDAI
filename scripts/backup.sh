#!/bin/sh
# Runs on the host from the Compose project root. Published artifacts are immutable.
set -eu
umask 077
target="backups/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p backups
mkdir "$target"
docker compose exec -T postgres sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' > "$target/db.dump"
docker compose exec -T backend tar -C /artifacts -czf - . > "$target/artifacts.tar.gz"
(cd "$target" && sha256sum db.dump artifacts.tar.gz > SHA256SUMS)
printf '%s\n' "$target"
