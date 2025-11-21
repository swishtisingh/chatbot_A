const express = require('express');
const cors = require('cors');
const app = express();
const PORT = 8000;

// CORS configuration to match the expected headers
const corsOptions = {
  origin: 'http://localhost:3001',
  methods: ['GET', 'POST', 'OPTIONS'],
  allowedHeaders: [
    'Accept',
    'Accept-Language', 
    'Connection',
    'Origin',
    'Referer',
    'Sec-Fetch-Dest',
    'Sec-Fetch-Mode',
    'Sec-Fetch-Site',
    'Sec-GPC',
    'User-Agent',
    'sec-ch-ua',
    'sec-ch-ua-mobile',
    'sec-ch-ua-platform',
    'Content-Type'
  ],
  credentials: true
};

// Middleware
app.use(cors(corsOptions));
app.use(express.json());

// Categories endpoint - matches the curl command
app.get('/categories', (req, res) => {
  try {
    // Sample HR categories data
    const categories = [
      { id: 1, name: 'Leave Management', description: 'Annual leave, sick leave, personal leave requests' },
      { id: 2, name: 'Payroll & Benefits', description: 'Payslips, salary inquiries, employee benefits' },
      { id: 3, name: 'Company Policies', description: 'HR policies, code of conduct, guidelines' },
      { id: 4, name: 'Employee Support', description: 'General HR support and assistance' },
      { id: 5, name: 'Training & Development', description: 'Learning opportunities and skill development' },
      { id: 6, name: 'Performance Management', description: 'Reviews, feedback, and performance tracking' }
    ];

    res.json(categories);
  } catch (error) {
    console.error('Error in /categories endpoint:', error);
    res.status(500).json({
      error: 'Internal server error',
      message: 'Failed to fetch categories'
    });
  }
});

// Sample API endpoints
app.get('/api/welcome', (req, res) => {
  try {
    res.json({
      success: true,
      message: 'Hello! Welcome to HR ChatBot API. I\'m here to assist you with all your HR-related queries.',
      data: {
        timestamp: new Date().toISOString(),
        version: '1.0.0'
      }
    });
  } catch (error) {
    res.status(500).json({
      success: false,
      message: 'Internal server error'
    });
  }
});

app.post('/api/chat', (req, res) => {
  try {
    const { message } = req.body;
    
    if (!message) {
      return res.status(400).json({
        success: false,
        message: 'Message is required'
      });
    }

    // Simple response logic based on message content
    let responseMessage = '';
    const lowercaseMessage = message.toLowerCase();

    if (lowercaseMessage.includes('leave') || lowercaseMessage.includes('vacation')) {
      responseMessage = 'I can help you with leave requests. Our HR system supports annual leave, sick leave, and personal leave applications.';
    } else if (lowercaseMessage.includes('payslip') || lowercaseMessage.includes('salary')) {
      responseMessage = 'For payslip inquiries, you can access your current and previous payslips through the HR portal. I can guide you through the process.';
    } else if (lowercaseMessage.includes('benefits') || lowercaseMessage.includes('insurance')) {
      responseMessage = 'Our employee benefits include comprehensive health insurance, retirement plans, wellness programs, and various perks. What specific benefit information do you need?';
    } else if (lowercaseMessage.includes('policy') || lowercaseMessage.includes('policies')) {
      responseMessage = 'I can help you find company policies including HR policies, code of conduct, and remote work guidelines. What policy are you looking for?';
    } else {
      responseMessage = `Thank you for your query: "${message}". I'm here to help you with HR-related questions. Feel free to ask about leaves, payslips, benefits, or policies.`;
    }

    res.json({
      success: true,
      message: responseMessage,
      data: {
        originalMessage: message,
        timestamp: new Date().toISOString()
      }
    });
  } catch (error) {
    res.status(500).json({
      success: false,
      message: 'Internal server error'
    });
  }
});

// Health check endpoint
app.get('/api/health', (req, res) => {
  res.json({
    success: true,
    message: 'HR ChatBot API is running',
    data: {
      status: 'healthy',
      timestamp: new Date().toISOString()
    }
  });
});

app.listen(PORT, () => {
  // console.log(`HR ChatBot API server is running on http://localhost:${PORT}`);
  // console.log(`Categories endpoint: http://localhost:${PORT}/categories`);
  // console.log(`Health check: http://localhost:${PORT}/api/health`);
});