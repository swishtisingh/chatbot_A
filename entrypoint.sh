#!/bin/sh
set -e

echo "========================================"
echo "🚀 Container startup initiated"
echo "========================================"

# --------------------------------------------------
# OAuth2 Proxy Setup
# --------------------------------------------------
if [ -n "$OAUTH2_PROXY_CLIENT_ID" ] && [ -n "$OAUTH2_PROXY_CLIENT_SECRET" ]; then
    echo "🔐 OAuth2 environment detected. Starting OAuth2 proxy..."

    envsubst < /etc/oauth2-proxy.cfg > /app/oauth2-proxy-new.cfg

    oauth2-proxy --config /app/oauth2-proxy-new.cfg &
    OAUTH2_PID=$!

    echo "✅ OAuth2-proxy started (PID: $OAUTH2_PID)"
else
    echo "⚠️  OAuth2 environment variables not set."
    echo "⚠️  Running backend without OAuth2 authentication."
fi

# --------------------------------------------------
# Start Nginx
# --------------------------------------------------
echo "🌐 Starting Nginx..."
nginx &
NGINX_PID=$!

echo "✅ Nginx started (PID: $NGINX_PID)"

# --------------------------------------------------
# Database Migrations (Alembic)
# --------------------------------------------------
echo "----------------------------------------"
echo "🗄️  Running database migrations"
echo "----------------------------------------"

cd /app/backend

echo "🔍 Checking Alembic version integrity..."
if python3 fix_alembic_version.py 2>/dev/null; then
    echo "✅ Alembic version verified or fixed"
else
    echo "ℹ️  Alembic version check skipped (first run or table not present)"
fi

echo "⬆️  Applying Alembic migrations..."
if python3 -m alembic upgrade head; then
    echo "✅ Database migrations completed successfully"
else
    echo "❌ ERROR: Database migrations failed"
    exit 1
fi

# --------------------------------------------------
# Start Backend (Main Process)
# --------------------------------------------------
echo "----------------------------------------"
echo "🐍 Starting Python backend (Uvicorn)"
echo "----------------------------------------"

exec python3 -m uvicorn main:app --host 0.0.0.0 --port 8000
