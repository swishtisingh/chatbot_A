# HR Chatbot - Docker Setup

This document provides instructions for running the HR Chatbot application using Docker and Docker Compose.

## Architecture

- **Frontend**: React + Vite + TypeScript (Port 3000)
- **Backend**: FastAPI + Python (Port 8000)
- **Reverse Proxy**: Nginx (serves frontend and proxies API calls)

## Quick Start

### Prerequisites

- Docker Engine 20.10+
- Docker Compose 2.0+

### Production Deployment

1. **Clone and navigate to the project directory**
   ```bash
   cd hr-chatbot
   ```

2. **Configure environment variables**
   ```bash
   # Copy and edit the backend environment file
   cp backend/.env.example backend/.env
   # Edit backend/.env with your Azure QnA settings
   ```

3. **Build and start all services**
   ```bash
   docker-compose up --build
   ```

4. **Access the application**
   - Frontend: http://localhost:3000
   - Backend API: http://localhost:8000
   - API Documentation: http://localhost:8000/docs

### Development Environment

For development with hot reloading:

```bash
# Start development services
docker-compose --profile dev up --build

# Access development services
# Frontend: http://localhost:8080 (with hot reload)
# Backend: http://localhost:8001 (with auto-reload)
```

## Services

### Frontend (hr-chatbot-frontend)
- **Technology**: React + Vite + TypeScript
- **Production Port**: 3000 (Nginx)
- **Development Port**: 8080 (Vite dev server)
- **Features**:
  - Multi-language support (English/Japanese)
  - Real-time chat interface
  - Responsive design
  - Static asset optimization

### Backend (hr-chatbot-backend)
- **Technology**: FastAPI + Python
- **Port**: 8000
- **Features**:
  - RESTful API
  - Azure QnA Maker integration
  - Question suggestions
  - Health check endpoints

## Configuration

### Backend Environment Variables

Create `backend/.env` file with the following variables:

```env
# Default language
DEFAULT_LANG=en

# Azure QnA Maker Configuration
AZURE_QNA_ENDPOINT=https://your-qna-service.cognitiveservices.azure.com
AZURE_QNA_KEY=your-qna-key
AZURE_QNA_EN_PROJECT=your-english-project-name
AZURE_QNA_JP_PROJECT=your-japanese-project-name
```

## Docker Commands

### Basic Operations

```bash
# Start all services (production)
docker-compose up

# Start all services in background
docker-compose up -d

# Start development services
docker-compose --profile dev up

# Stop all services
docker-compose down

# View logs
docker-compose logs
docker-compose logs hr-chatbot-frontend
docker-compose logs hr-chatbot-backend

# Rebuild specific service
docker-compose build hr-chatbot-frontend
docker-compose build hr-chatbot-backend
```

### Maintenance

```bash
# Remove all containers and volumes
docker-compose down -v

# Remove all images
docker-compose down --rmi all

# Clean up Docker system
docker system prune -a
```

## Health Checks

Both services include health checks:

- **Frontend**: http://localhost:3000/health
- **Backend**: http://localhost:8000/health

Monitor service health:
```bash
docker-compose ps
```

## API Endpoints

### Backend API Routes

- `GET /health` - Service health check
- `POST /ask` - Ask a question to the QnA system
- `GET /suggest` - Get question suggestions
- `GET /categories` - Get available categories
- `GET /subcategories` - Get subcategories
- `GET /questions` - Get questions for a category
- `GET /answer` - Get answer for a specific question

### API Documentation

Interactive API documentation is available at:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## Networking

Services communicate through a custom Docker network `hr-chatbot-network`:

- Frontend → Backend: Internal service communication
- Client → Frontend: Port 3000 (production) or 8080 (development)
- Client → Backend: Port 8000 (direct API access)

## Volumes

- **Backend Data**: `./backend/data` mounted as read-only for QnA data files
- **Development**: Source code mounted for hot reloading

## Security Features

- Non-root users in containers
- Security headers in Nginx
- Health check monitoring
- Network isolation

## Troubleshooting

### Common Issues

1. **Port conflicts**: Ensure ports 3000, 8000, 8001, 8080 are available
2. **Environment variables**: Verify backend/.env file exists and contains correct values
3. **Network issues**: Check if services can communicate using `docker-compose logs`

### Debug Commands

```bash
# Check service status
docker-compose ps

# View real-time logs
docker-compose logs -f

# Execute commands in running container
docker-compose exec hr-chatbot-backend bash
docker-compose exec hr-chatbot-frontend sh

# Test backend health
curl http://localhost:8000/health

# Test frontend health
curl http://localhost:3000/health
```

### Performance Tuning

For production deployment, consider:

1. **Resource limits**: Add CPU/memory limits to services
2. **Scaling**: Use Docker Swarm or Kubernetes for multiple replicas
3. **Monitoring**: Implement monitoring with Prometheus/Grafana
4. **Logging**: Configure centralized logging with ELK stack

## Development Workflow

1. **Make changes to code**
2. **For frontend**: Changes auto-reload in development mode
3. **For backend**: Changes auto-reload with uvicorn --reload
4. **Test changes**: Use development URLs
5. **Build production**: Use main docker-compose.yml

## Production Deployment

For production deployment:

1. **Set up reverse proxy** (Traefik, Nginx, or cloud load balancer)
2. **Configure SSL certificates**
3. **Set up monitoring and logging**
4. **Configure backup strategies**
5. **Implement CI/CD pipelines**

## Support

For issues and questions:
- Check the logs: `docker-compose logs`
- Verify environment variables
- Ensure all ports are available
- Check service health endpoints