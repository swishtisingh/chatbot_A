#!/bin/sh

# Process oauth2-proxy config with environment variables
envsubst < /etc/oauth2-proxy.cfg > /app/oauth2-proxy-new.cfg

# Start oauth2-proxy in background
oauth2-proxy --config /app/oauth2-proxy-new.cfg &

# Start nginx in background
nginx &

# Start Python backend with uvicorn (this should be the main process)
cd /app/backend
exec python3 -m uvicorn main:app --host 0.0.0.0 --port 8000
