# HR ChatBot API

Simple Express.js API server for the HR ChatBot application.

## Setup

1. Install dependencies:
```bash
npm install
```

2. Start the development server:
```bash
npm run dev
```

Or start the production server:
```bash
npm start
```

The API will be available at `http://localhost:3001`

## API Endpoints

### GET /api/welcome
Returns a welcome message when the chat interface is activated.

**Response:**
```json
{
  "success": true,
  "message": "Hello! Welcome to HR ChatBot API...",
  "data": {
    "timestamp": "2024-01-01T00:00:00.000Z",
    "version": "1.0.0"
  }
}
```

### POST /api/chat
Processes chat messages and returns appropriate responses.

**Request:**
```json
{
  "message": "I need help with leave request"
}
```

**Response:**
```json
{
  "success": true,
  "message": "I can help you with leave requests...",
  "data": {
    "originalMessage": "I need help with leave request",
    "timestamp": "2024-01-01T00:00:00.000Z"
  }
}
```

### GET /api/health
Health check endpoint to verify API status.

**Response:**
```json
{
  "success": true,
  "message": "HR ChatBot API is running",
  "data": {
    "status": "healthy",
    "timestamp": "2024-01-01T00:00:00.000Z"
  }
}
```