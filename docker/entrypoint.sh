#!/bin/sh
# entrypoint.sh — API container startup
# 1. Wait for PostgreSQL to accept connections
# 2. Load Parquet data on first start (skip if already populated)
# 3. Hand off to uvicorn

set -e

# ---------------------------------------------------------------------------
# 1. Wait for PostgreSQL
# ---------------------------------------------------------------------------
echo "[entrypoint] Waiting for PostgreSQL at ${DB_HOST:-localhost}:${DB_PORT:-5432}..."
until python - <<'EOF'
import sys, os
sys.path.insert(0, "/app")
from database.session import get_engine
from sqlalchemy import text
try:
    engine = get_engine()
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    sys.exit(0)
except Exception as e:
    print(f"  not ready: {e}", file=sys.stderr)
    sys.exit(1)
EOF
do
  sleep 2
done
echo "[entrypoint] PostgreSQL ready."

# ---------------------------------------------------------------------------
# 2. Load data if tables are empty
# ---------------------------------------------------------------------------
ROW_COUNT=$(python - <<'EOF'
import sys
sys.path.insert(0, "/app")
try:
    from database.session import get_engine
    from sqlalchemy import text
    engine = get_engine()
    with engine.connect() as conn:
        n = conn.execute(text(
            "SELECT COUNT(*) FROM information_schema.tables "
            "WHERE table_name = 'master_bank_statistics'"
        )).scalar()
        if n == 0:
            print(0)
        else:
            print(conn.execute(text("SELECT COUNT(*) FROM master_bank_statistics")).scalar())
except Exception:
    print(0)
EOF
)

if [ "$ROW_COUNT" = "0" ]; then
    echo "[entrypoint] First run — creating schema and loading data..."
    python scripts/load_postgres.py --rebuild
    echo "[entrypoint] Data load complete."
else
    echo "[entrypoint] Data already loaded (${ROW_COUNT} rows in master_bank_statistics). Skipping."
fi

# ---------------------------------------------------------------------------
# 3. Start the API
# ---------------------------------------------------------------------------
echo "[entrypoint] Starting uvicorn..."
exec uvicorn api.main:app \
    --host 0.0.0.0 \
    --port 8000 \
    --workers 2 \
    --log-level info
