# ============================================================
# Multi-stage Dockerfile for HR Chatbot (Frontend + Backend)
# ============================================================

# ===== FRONTEND BUILD STAGE =====
FROM node:18-alpine AS frontend-builder

WORKDIR /app/frontend

# Install build dependencies
RUN apk add --no-cache libc6-compat

# Copy package files
COPY frontend/package.json frontend/package-lock.json* ./

# Install ALL dependencies (including devDependencies for vite)
RUN npm ci && npm cache clean --force

# Copy frontend source
COPY frontend/ ./

# Build the frontend
RUN npm run build


# ===== BACKEND BUILD STAGE =====
FROM python:3.11-slim AS backend-builder

WORKDIR /app/backend

# Install system dependencies for Python
RUN apt-get update && apt-get install -y \
    curl \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy backend requirements and install into a venv
COPY backend/requirements.txt ./
RUN python -m venv /app/venv \
    && /app/venv/bin/pip install --no-cache-dir -r requirements.txt

# Copy backend source code
COPY backend/ ./

ENV PATH="/app/venv/bin:$PATH"


# ===== FINAL PRODUCTION STAGE =====
FROM nginx:alpine AS production

# Install required packages
RUN apk add --no-cache \
    curl \
    supervisor \
    python3 \
    py3-pip \
    python3-dev \
    gcc \
    musl-dev \
    linux-headers

# Create application directory
WORKDIR /app

# Install Python dependencies directly in the final stage
COPY backend/requirements.txt ./backend/
RUN python3 -m pip install --no-cache-dir --upgrade pip --break-system-packages && \
    python3 -m pip install --no-cache-dir -r ./backend/requirements.txt --break-system-packages

# Copy backend application
COPY --from=backend-builder /app/backend ./backend

# Ensure venv is active
ENV PATH="/app/venv/bin:$PATH"

# Copy built frontend files
COPY --from=frontend-builder /app/frontend/dist /usr/share/nginx/html

# Copy nginx configuration
COPY nginx-unified.conf /etc/nginx/nginx.conf

# Create supervisor configuration
RUN mkdir -p /etc/supervisor/conf.d
COPY supervisord.conf /etc/supervisor/conf.d/supervisord.conf

# Create non-root user
RUN addgroup -g 1001 -S appgroup && \
    adduser -S appuser -u 1001 -G appgroup

# Create necessary directories and set proper permissions
RUN mkdir -p /tmp && \
    chown -R appuser:appgroup /app && \
    chown -R appuser:appgroup /var/cache/nginx && \
    chown -R appuser:appgroup /var/log/nginx && \
    chown -R appuser:appgroup /etc/nginx/conf.d && \
    touch /var/run/nginx.pid && \
    chown -R appuser:appgroup /var/run/nginx.pid && \
    chown -R appuser:appgroup /tmp

# Switch to non-root user
USER appuser

# Expose ports
EXPOSE 8080 8000

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8080/health && curl -f http://localhost:8000/health || exit 1

# Labels
LABEL maintainer="HR Chatbot Team"
LABEL description="HR Chatbot - Unified Frontend and Backend"
LABEL version="1.0"

# Start both services using supervisor
CMD ["/usr/bin/supervisord", "-c", "/etc/supervisor/conf.d/supervisord.conf"]
