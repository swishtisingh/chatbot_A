#!/bin/sh

# Check if OAuth2 Proxy environment variables are set
if [ -n "$OAUTH2_PROXY_CLIENT_ID" ] && [ -n "$OAUTH2_PROXY_CLIENT_SECRET" ]; then
    echo "Starting with OAuth2 authentication..."

    # Process oauth2-proxy config with environment variables
    envsubst < /etc/oauth2-proxy.cfg > /app/oauth2-proxy-new.cfg

    # Start oauth2-proxy in background
    oauth2-proxy --config /app/oauth2-proxy-new.cfg &
    OAUTH2_PID=$!

    echo "OAuth2-proxy started with PID: $OAUTH2_PID"
else
    echo "WARNING: OAuth2 Proxy environment variables not set. Running without authentication!"
    echo "Set OAUTH2_PROXY_CLIENT_ID, OAUTH2_PROXY_CLIENT_SECRET, OAUTH2_PROXY_REDIRECT_URL, OAUTH2_PROXY_OIDC_ISSUER_URL, and OAUTH2_PROXY_COOKIE_SECRET to enable authentication."
fi

# Start nginx in background
nginx &
NGINX_PID=$!

echo "Nginx started with PID: $NGINX_PID"

# Start Python backend with uvicorn (this should be the main process)
cd /app/backend
exec python3 -m uvicorn main:app --host 0.0.0.0 --port 8000
