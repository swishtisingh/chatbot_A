#!/bin/sh
set -e

echo "========================================"
echo "Container startup initiated"
echo "========================================"

# --- helper functions --------------------------------------------------------

start_oauth_proxy() {
  if [ -n "$OAUTH2_PROXY_CLIENT_ID" ] && [ -n "$OAUTH2_PROXY_CLIENT_SECRET" ]; then
    echo "OAuth2 environment detected. Starting OAuth2 proxy..."
    envsubst < /etc/oauth2-proxy.cfg > /app/oauth2-proxy-new.cfg
    oauth2-proxy --config /app/oauth2-proxy-new.cfg &
    OAUTH2_PID=$!
    echo "OAuth2-proxy started (PID: $OAUTH2_PID)"
  else
    echo "OAuth2 environment variables not set."
    echo "Running backend without OAuth2 authentication."
  fi
}

start_nginx() {
  echo "Starting Nginx..."
  nginx &
  NGINX_PID=$!
  echo "Nginx started (PID: $NGINX_PID)"
}

wait_for_db() {
  DB_HOST=${MYSQL_HOST:-127.0.0.1}
  DB_PORT=${MYSQL_PORT:-3306}
  echo "----------------------------------------"
  echo "Waiting for MySQL at ${DB_HOST}:${DB_PORT} ..."
  for i in $(seq 1 30); do
    python3 - <<'PY'
import os, sys
import mysql.connector

host = os.environ.get("MYSQL_HOST", "127.0.0.1")
port = int(os.environ.get("MYSQL_PORT", "3306"))
user = os.environ.get("MYSQL_USER", "root")
password = os.environ.get("MYSQL_PASS", "")

try:
    mysql.connector.connect(host=host, port=port, user=user, password=password)
    sys.exit(0)
except Exception:
    sys.exit(1)
PY
    if [ $? -eq 0 ]; then
        echo "MySQL is up."
        break
    fi
    echo "MySQL not reachable yet, retrying... ($i/30)"
    sleep 2
  done
}

run_migrations() {
  echo "----------------------------------------"
  echo "Running database migrations"
  echo "----------------------------------------"
  cd /app/backend

  # Detect Alembic state and table count
  STAMP_HEAD=0
  python3 - <<'PY'
import os
import mysql.connector

host = os.environ.get("MYSQL_HOST", "127.0.0.1")
port = int(os.environ.get("MYSQL_PORT", "3306"))
user = os.environ.get("MYSQL_USER", "root")
password = os.environ.get("MYSQL_PASS", "")
db = os.environ.get("MYSQL_DB", "hrchatbot")

try:
    conn = mysql.connector.connect(host=host, port=port, user=user, password=password, database=db)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s AND table_name='alembic_version'", (db,))
    exists = cur.fetchone()[0] > 0
    rowcount = 0
    tables_total = 0
    cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s AND table_type='BASE TABLE'", (db,))
    tables_total = cur.fetchone()[0]
    if exists:
        cur.execute("SELECT COUNT(*) FROM alembic_version")
        rowcount = cur.fetchone()[0]
    with open("/tmp/alembic_version_state", "w") as f:
        f.write(f"{int(exists)}|{rowcount}|{tables_total}")
    cur.close()
    conn.close()
except Exception:
    with open("/tmp/alembic_version_state", "w") as f:
        f.write("0|0|0")
PY

  if [ -f /tmp/alembic_version_state ]; then
    STATE=$(cat /tmp/alembic_version_state)
    EXISTS=$(echo "$STATE" | cut -d'|' -f1)
    ROWS=$(echo "$STATE" | cut -d'|' -f2)
    TABLES=$(echo "$STATE" | cut -d'|' -f3)

    if [ "$EXISTS" = "1" ] && [ "$ROWS" -gt 0 ] && [ "$TABLES" -le 1 ]; then
        echo "Only alembic_version table found; clearing version to run full migration."
        python3 - <<'PY'
import os, mysql.connector
host = os.environ.get("MYSQL_HOST", "127.0.0.1")
port = int(os.environ.get("MYSQL_PORT", "3306"))
user = os.environ.get("MYSQL_USER", "root")
password = os.environ.get("MYSQL_PASS", "")
db = os.environ.get("MYSQL_DB", "hrchatbot")
conn = mysql.connector.connect(host=host, port=port, user=user, password=password, database=db)
cur = conn.cursor()
cur.execute("DELETE FROM alembic_version")
conn.commit()
cur.close()
conn.close()
PY
        ROWS=0
    fi

    if [ "$EXISTS" = "0" ] && [ "$TABLES" -gt 0 ]; then
        STAMP_HEAD=1
        echo "alembic_version missing but ${TABLES} tables found; stamping head to align."
    elif [ "$ROWS" -gt 0 ]; then
        echo "alembic_version table found with entries; running standard upgrade."
    else
        echo "No alembic version rows found; running full upgrade from base."
    fi
  fi

  echo "Checking Alembic version integrity..."
  if python3 fix_alembic_version.py 2>/dev/null; then
      echo "Alembic version verified or fixed"
  else
      echo "Alembic version check skipped (first run or table not present)"
  fi

  if [ "$STAMP_HEAD" -eq 1 ]; then
      REVISION=$(python3 - <<'PY'
from alembic.config import Config
from alembic.script import ScriptDirectory

cfg = Config("alembic.ini")
script = ScriptDirectory.from_config(cfg)
heads = list(script.get_heads())
print(heads[0] if heads else "head")
PY
)
      echo "Stamping database to revision ${REVISION}..."
      if ! python3 -m alembic stamp "$REVISION"; then
          echo "ERROR: Alembic stamp failed"
          exit 1
      fi
  fi

  echo "Applying Alembic migrations..."
  if python3 -m alembic upgrade head; then
      echo "Database migrations completed successfully"
  else
      echo "ERROR: Database migrations failed"
      exit 1
  fi
}

start_app() {
  echo "----------------------------------------"
  echo "Starting Python backend (Uvicorn)"
  echo "----------------------------------------"
  exec python3 -m uvicorn main:app --host 0.0.0.0 --port 8000
}

# --- main flow ---------------------------------------------------------------
start_oauth_proxy
start_nginx
wait_for_db
run_migrations
start_app
