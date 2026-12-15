#!/bin/bash
# Start a temporary PostgreSQL server, using a cached image and memory-only data.
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
cd "$root"
test_python=${LIFEOS_AUDIT_PYTHON:-python3}
docker_local() {
  env -u DOCKER_HOST -u DOCKER_CONTEXT -u DOCKER_TLS -u DOCKER_TLS_VERIFY -u DOCKER_CERT_PATH     docker --host=unix:///var/run/docker.sock "$@"
}
scratch=$(mktemp -d "$root/../lifeos-audit-pg.XXXXXX")
identifier=""
stop_test_service() {
  if [ -n "$identifier" ]; then
    docker_local stop --time 5 "$identifier" >/dev/null || true
  fi
}
trap stop_test_service EXIT
identifier=$(docker_local run -d --rm --pull=never   -p 127.0.0.1::5432   --tmpfs /var/lib/postgresql/data:rw,nosuid,size=128m   -e POSTGRES_DB=lifeos_audit_disposable   -e POSTGRES_USER=audit_runner   -e POSTGRES_PASSWORD=audit-dummy-container-password   postgres:16-alpine)
for attempt in $(seq 1 25); do
  if docker_local exec "$identifier" pg_isready -h 127.0.0.1 -U audit_runner -d lifeos_audit_disposable >/dev/null 2>&1; then
    break
  fi
  if [ "$attempt" -eq 25 ]; then
    printf '%s\n' 'The isolated PostgreSQL server did not become ready.' >&2
    exit 1
  fi
  sleep 1
done
address=$(docker_local port "$identifier" 5432/tcp)
case "$address" in
  127.0.0.1:*) ;;
  *) printf '%s\n' 'The isolated service did not bind to loopback.' >&2; exit 1 ;;
esac
printf '%s\n' 'PostgreSQL 16, cached image, disposable loopback instance, synthetic schemas and mocked providers.'
LIFEOS_AUDIT_EPHEMERAL_PG="postgresql+psycopg://audit_runner:audit-dummy-container-password@$address/lifeos_audit_disposable"   PYTHONDONTWRITEBYTECODE=1 LIFEOS_INTEGRATION_WORKERS=0 "$test_python" -m pytest -q -p no:cacheprovider --tb=short   --basetemp "$scratch/pytest" audit/tests/test_contracts_and_recovery.py audit/tests/test_coach_phase1.py   -k 'replayed_learning or mail_history_timeout or drive_deduplicates or mock_meta_timeout or concurrent_claim or poison_command or verification_transitions or signed_receipts or early_whatsapp or dashboard_is_compact or operations_monitors or coach'

# Only the isolated synthetic database is backed up and restored.
docker_local exec "$identifier" pg_dump -U audit_runner -d lifeos_audit_disposable -Fc > "$scratch/dummy-backup.dump"
docker_local exec "$identifier" createdb -U audit_runner lifeos_audit_restore_check
docker_local exec -i "$identifier" pg_restore -U audit_runner -d lifeos_audit_restore_check --exit-on-error < "$scratch/dummy-backup.dump"
origin=$(docker_local exec "$identifier" pg_dump -U audit_runner -d lifeos_audit_disposable --data-only --inserts --no-owner --no-privileges | rg '^INSERT INTO ' | sha256sum | cut -d' ' -f1)
restored=$(docker_local exec "$identifier" pg_dump -U audit_runner -d lifeos_audit_restore_check --data-only --inserts --no-owner --no-privileges | rg '^INSERT INTO ' | sha256sum | cut -d' ' -f1)
test "$origin" = "$restored"
printf '%s\n' 'Backup/restore: synthetic INSERT streams matched after a separate temporary database restore.'
