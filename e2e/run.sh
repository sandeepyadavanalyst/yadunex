#!/usr/bin/env bash
# Full-stack E2E: fresh database → backend API → web portal → platform console → Playwright journey.
# Requires: PostgreSQL with infra/postgres/init.sql applied, uv, pnpm, Playwright with Chromium.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export YX_DB_NAME=yadunex_e2e
export YX_EMAIL_BACKEND=django.core.mail.backends.filebased.EmailBackend
export YX_EMAIL_FILE_PATH="${YX_EMAIL_FILE_PATH:-$(mktemp -d)}"
export DJANGO_SETTINGS_MODULE=config.settings.dev
# A Redis database of its own, emptied per run: rate-limit counters from a previous run must not leak in.
export YX_REDIS_URL="${YX_E2E_REDIS_URL:-redis://localhost:6379/9}"
export YX_OUT="${YX_OUT:-$ROOT/e2e/out}"
OWNER_PW="${YX_DB_OWNER_PASSWORD:-yadunex_owner_dev}"
mkdir -p "$YX_OUT"
PIDS=()
# Each server runs in its own process group (setsid) so cleanup stops the real servers, not just wrappers.
cleanup() { for p in "${PIDS[@]}"; do kill -- "-$p" 2>/dev/null || kill "$p" 2>/dev/null || true; done; }
trap cleanup EXIT

for port in 8000 3000 3001; do
  if curl -fs -o /dev/null "http://127.0.0.1:$port" 2>/dev/null; then echo "port $port is already in use" >&2; exit 1; fi
done
echo "→ fresh database $YX_DB_NAME"
PGPASSWORD=$OWNER_PW psql -h localhost -U yadunex_owner -d postgres -qc "DROP DATABASE IF EXISTS $YX_DB_NAME WITH (FORCE)" -c "CREATE DATABASE $YX_DB_NAME"
PGPASSWORD=$OWNER_PW psql -h localhost -U yadunex_owner -d $YX_DB_NAME -q \
  -c "GRANT USAGE ON SCHEMA public TO yadunex_app" \
  -c "ALTER DEFAULT PRIVILEGES FOR ROLE yadunex_owner IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO yadunex_app" \
  -c "ALTER DEFAULT PRIVILEGES FOR ROLE yadunex_owner IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO yadunex_app"

cd "$ROOT/backend"
uv run python manage.py migrate --database owner -v0
uv run python -c "import django; django.setup(); from django.core.cache import cache; cache.clear()"
printf 'Platform-Admin-Pass-2026!\n' | uv run python manage.py create_platform_admin root@yadunex.test >/dev/null
# Enforce platform MFA exactly as in production for this run.
cat > /tmp/yx_e2e_settings.py <<'PY'
from config.settings.dev import *  # noqa
YX_AUTH["PLATFORM_REQUIRE_MFA"] = True  # noqa
PY
cp /tmp/yx_e2e_settings.py config/settings/e2e_local.py
DJANGO_SETTINGS_MODULE=config.settings.e2e_local setsid uv run python manage.py runserver 127.0.0.1:8000 --noreload > "$YX_OUT/backend.log" 2>&1 &
PIDS+=($!)

cd "$ROOT"
pnpm --filter @yadunex/web build >/dev/null
pnpm --filter @yadunex/admin build >/dev/null
YX_BACKEND_URL=http://127.0.0.1:8000 setsid pnpm --filter @yadunex/web start > "$YX_OUT/web.log" 2>&1 &
PIDS+=($!)
YX_BACKEND_URL=http://127.0.0.1:8000 setsid pnpm --filter @yadunex/admin start > "$YX_OUT/admin.log" 2>&1 &
PIDS+=($!)
for url in http://127.0.0.1:8000/api/schema http://127.0.0.1:3000/login http://127.0.0.1:3001/login; do
  for _ in $(seq 60); do curl -fs -o /dev/null "$url" && break; sleep 0.5; done
done

node "$ROOT/e2e/smoke.mjs"
rm -f "$ROOT/backend/config/settings/e2e_local.py"
