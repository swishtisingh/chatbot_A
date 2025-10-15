# HR Chatbot - Unified Docker Container

This setup builds both the frontend and backend into a single Docker container for simplified deployment.

## Architecture

**Single Container with:**
- **Frontend**: React + Vite + TypeScript (served by Nginx on port 80)
- **Backend**: FastAPI + Python (running on port 8000)
- **Process Manager**: Supervisor (manages both services)
- **Reverse Proxy**: Nginx (serves frontend + proxies `/api/*` to backend)

## Quick Start

### Prerequisites

- Docker Engine 20.10+
- Docker Compose 2.0+ (optional)

### Option 1: Docker Build & Run

```bash
# Navigate to project root
cd hr-chatbot

# Copy and configure environment
cp backend/.env.example backend/.env
# Edit backend/.env with your Azure QnA settings

# Build the unified container
docker build -t hr-chatbot-unified .

# Run the container
docker run -p 3000:80 -p 8000:8000 --env-file backend/.env hr-chatbot-unified
```

### Option 2: Docker Compose

```bash
# Using the unified docker-compose file
docker-compose -f docker-compose.unified.yml up --build

# For development with volume mounts
docker-compose -f docker-compose.unified.yml --profile dev up --build
```

## Access Points

- **Application**: http://localhost:3000
- **Frontend Health**: http://localhost:3000/health
- **Backend API**: http://localhost:3000/api/* (proxied through nginx)
- **Direct Backend**: http://localhost:8000 (if port 8000 is exposed)
- **API Docs**: http://localhost:8000/docs (if port 8000 is exposed)

## Container Structure

```
/app/
├── backend/           # FastAPI application
│   ├── main.py
│   ├── requirements.txt
│   └── data/         # QnA data files
└── /usr/share/nginx/html/  # Built React frontend files
```

## Process Management

The container runs **Supervisor** which manages:

1. **FastAPI Backend** (uvicorn server on port 8000)
2. **Nginx Frontend** (static files + API proxy on port 80)

Both processes run as non-root user `appuser` for security.

## API Routing

- `http://localhost:3000/` → React frontend
- `http://localhost:3000/api/*` → Backend API (nginx proxy)
- `http://localhost:8000/*` → Direct backend access (if exposed)

## Environment Variables

Configure in `backend/.env`:

```env
DEFAULT_LANG=en
AZURE_QNA_ENDPOINT=https://your-qna-service.cognitiveservices.azure.com
AZURE_QNA_KEY=your-subscription-key
AZURE_QNA_EN_PROJECT=your-english-project
AZURE_QNA_JP_PROJECT=your-japanese-project
```

## Build Process

The Dockerfile uses a **3-stage build**:

1. **Frontend Stage**: Builds React app with Node.js
2. **Backend Stage**: Prepares Python dependencies
3. **Production Stage**: Combines both in nginx:alpine with supervisor

## Commands

### Basic Operations

```bash
# Build
docker build -t hr-chatbot-unified .

# Run with port mapping
docker run -p 3000:80 hr-chatbot-unified

# Run with environment file
docker run -p 3000:80 --env-file backend/.env hr-chatbot-unified

# Run in background
docker run -d -p 3000:80 --name hr-chatbot hr-chatbot-unified

# View logs
docker logs hr-chatbot

# Stop container
docker stop hr-chatbot
```

### Development

```bash
# Build development version with volume mounts
docker-compose -f docker-compose.unified.yml --profile dev up --build

# Access development version
# Frontend: http://localhost:3001
# Backend: http://localhost:8001
```

## Health Checks

The container includes health checks for both services:

```bash
# Check container health
docker ps

# Manual health check
curl http://localhost:3000/health          # Frontend
curl http://localhost:8000/health          # Backend (if exposed)
```

## Debugging

### View Process Status

```bash
# Enter running container
docker exec -it hr-chatbot sh

# Check supervisor status
supervisorctl status

# View logs
supervisorctl tail fastapi
supervisorctl tail nginx
```

### Common Issues

1. **Port conflicts**: Ensure ports 3000 and 8000 are available
2. **Environment variables**: Verify backend/.env exists and contains correct Azure QnA settings
3. **Build failures**: Check if both frontend/package.json and backend/requirements.txt exist

### Log Monitoring

```bash
# Follow all container logs
docker logs -f hr-chatbot

# Real-time logs from docker-compose
docker-compose -f docker-compose.unified.yml logs -f
```

## Production Deployment

For production use:

1. **Use HTTPS**: Set up SSL termination (Traefik, cloud load balancer)
2. **Environment security**: Use Docker secrets or external secret management
3. **Resource limits**: Add CPU/memory limits to container
4. **Monitoring**: Implement health check monitoring
5. **Backup**: Ensure data volume backup strategy

### Example Production Run

```bash
docker run -d \
  --name hr-chatbot-prod \
  --restart unless-stopped \
  -p 3000:80 \
  --memory=1g \
  --cpus=1.0 \
  --env-file backend/.env \
  -v $(pwd)/backend/data:/app/backend/data:ro \
  hr-chatbot-unified
```

## Advantages of Unified Container

✅ **Simplified deployment** - Single container to manage
✅ **Reduced complexity** - No inter-service networking needed
✅ **Faster startup** - No service dependencies to wait for
✅ **Smaller footprint** - Single base image, shared resources
✅ **Built-in API proxy** - No external reverse proxy needed

## Disadvantages

❌ **Monolithic** - Both services in one container
❌ **Less scalable** - Can't scale frontend/backend independently
❌ **Larger builds** - Must rebuild entire container for any change
❌ **Mixed concerns** - Different technologies in same container

## Comparison

| Approach | Use Case |
|----------|----------|
| **Unified Container** | Simple deployments, small to medium apps, single server |
| **Separate Containers** | Microservices, scaling, production environments |

Choose unified for simplicity, separate for scalability.