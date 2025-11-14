const API_BASE_URL = process.env.NODE_ENV === "development"
  ? "http://localhost:8000"
  : "/api";

// Session management
let currentUserId = '9876';
let currentSessionId = '';

// Get user ID from sessionStorage (stored in 'userEmail' key)
const getUserId = (): string => {
  let userId = sessionStorage.getItem('userEmail');
  console.log('🔥 getUserId called, userEmail from sessionStorage:', userId);

  // In development mode, '9876' is a valid fallback user ID
  const isDevelopment = process.env.NODE_ENV === "development";
  
  if (isDevelopment && userId === '9876') {
    console.log('✅ Using development user ID: 9876');
    return userId;
  }

  // Clean up old hardcoded value - try to get correct user ID from userData
  if (!userId || userId === '9876' || userId === 'local-dev-user-id') {
    console.warn('⚠️ WARNING: Invalid or fallback userEmail detected:', userId);

    // Try to get the correct user ID from userData
    const userData = sessionStorage.getItem('userData');
    if (userData) {
      try {
        const parsedData = JSON.parse(userData);
        if (parsedData.email) {
          console.log('✅ Recovered user ID from userData:', parsedData.email);
          userId = parsedData.email;
          sessionStorage.setItem('userEmail', userId); // Fix the session storage
        }
      } catch (e) {
        console.error('Failed to parse userData:', e);
      }
    }
  }

  if (!userId || userId === '9876' || userId === 'local-dev-user-id') {
    console.error('❌ ERROR: getUserId() - userEmail is still invalid after recovery attempt!');
    console.error('❌ sessionStorage keys:', Object.keys(sessionStorage));
    console.error('❌ User may not be properly authenticated. Please log in again.');
    
    // In development, fall back to '9876'
    if (isDevelopment) {
      console.log('⚙️ Development mode: Falling back to user ID 9876');
      return '9876';
    }
    
    // Return empty string instead of fallback to make the issue more visible
    return '';
  }

  return userId;
};

// Helper function to validate and get the correct userId
const getValidUserId = (userId?: string): string => {
  const isDevelopment = process.env.NODE_ENV === "development";
  
  // In development mode, '9876' is valid
  if (isDevelopment && userId === '9876') {
    console.log('✅ getValidUserId: Using development user ID: 9876');
    return userId;
  }
  
  // If userId is not provided or is an invalid fallback value, get from sessionStorage
  if (!userId || userId === '9876' || userId === 'local-dev-user-id' || userId.trim() === '') {
    console.log('🔍 getValidUserId: Invalid userId passed, fetching from sessionStorage');
    return getUserId();
  }
  // Return the valid userId
  return userId;
};

export const setUserSession = (userId: string, sessionId: string) => {
  currentUserId = userId;
  currentSessionId = sessionId;
};

export const getUserSession = () => ({
  userId: currentUserId,
  sessionId: currentSessionId
});

// Set the current session ID (used when loading a chat from history)
export const setCurrentSessionId = (sessionId: string) => {
  currentSessionId = sessionId;
  console.log('Session ID updated in apiService:', sessionId);
};

// Create new session
export const createNewSession = async (userId?: string): Promise<{success: boolean, sessionId?: string, message?: string}> => {
  try {
    const finalUserId = getValidUserId(userId);
    console.log('🔥 createNewSession: About to call API with userId:', finalUserId);
    console.log('🔥 createNewSession: sessionStorage.userEmail =', sessionStorage.getItem('userEmail'));

    const response = await fetch(`${API_BASE_URL}/sessions/new`, {
      method: 'POST',
      headers: {
        'accept': 'application/json',
        'x-user-id': finalUserId
      }
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    const data = await response.json();

    if (data && data.session_id) {
      // Update the current session ID
      currentSessionId = data.session_id;
      return {
        success: true,
        sessionId: data.session_id
      };
    } else {
      return {
        success: false,
        message: 'Invalid response structure from session API'
      };
    }
  } catch (error) {
    console.error('Error creating new session:', error);
    return {
      success: false,
      message: 'Failed to create new session. Please try again.'
    };
  }
};

// Type definition for better TypeScript support (optional)
interface Category {
  id: string;
  label: string;
  selected: boolean;
}

interface ApiResponse {
  success: boolean;
  message?: string;
  data?: {
    global_description: string;
    categories: Category[];
    message_id?: number;
  } | null;
}

interface Subcategory {
  id: string;
  label: string;
  selected: boolean;
}

interface SubcategoriesResponse {
  success: boolean;
  message?: string;
  data?: {
    subcategories: Subcategory[];
    sub_category_description?: string;
    message_id?: number;
  } | null;
}

interface Question {
  id: string;
  label: string;
  selected: boolean;
}

interface QuestionsResponse {
  success: boolean;
  message?: string;
  data?: {
    description: string;
    questions: Question[];
    message_id?: number;
  } | null;
}

interface AnswerResponse {
  success: boolean;
  message?: string;
  data?: {
    answer_html: string;
    matched_question: string;
    message_id?: number;
  } | null;
}

// New interface for the /ask endpoint
interface AskResponse {
  success: boolean;
  message?: string;
  data?: {
    mode: string;
    answer: string;
    confidence: number;
    source: string;
    message_id?: number;
  } | null;
}

interface HistoryItem {
  session_id: string;
  title: string;
  lang: string | null;
  updated_at: string;
  message_count: number;
  last_message_preview: string;
}

interface HistoryResponse {
  success: boolean;
  message?: string;
  data?: {
    items: HistoryItem[];
    total: number;
  } | null;
}

interface SessionMessage {
  id: number;
  role: string;
  message_text: string;
  answer_source: string | null;
  confidence: number | null;
  is_failed: number;
  created_utc: string;
  rating?: number | null;
}

interface SessionMessagesResponse {
  success: boolean;
  message?: string;
  data?: {
    items: SessionMessage[];
  } | null;
}

interface CreateUserResponse {
  success: boolean;
  message?: string;
  data?: {
    user_id: string;
    email: string;
    username: string;
    role?: string;
    active?: number;
  } | null;
}

export const apiService = {
  async getCategories(language: string = 'en', activeId: string = '', userId?: string, sessionId?: string): Promise<ApiResponse> {
    try {
      const finalUserId = getValidUserId(userId);
      const finalSessionId = sessionId || currentSessionId;
      console.log('🔥 getCategories: About to call API with userId:', finalUserId);

      const response = await fetch(`${API_BASE_URL}/categories?lang=${language}&active_id=${activeId}`, {
        method: 'GET',
        headers: {
          'accept': 'application/json',
          'x-user-id': finalUserId,
          'x-session-id': finalSessionId
        }
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      
      // Handle the API response structure
      if (data && data.global_description && Array.isArray(data.categories)) {
        return {
          success: true,
          message: `Successfully loaded ${data.categories.length} categories`,
          data: {
            global_description: data.global_description,
            categories: data.categories,
            message_id: data.message_id
          }
        };
      } else {
        // Handle unexpected response structure
        return {
          success: false,
          message: 'Invalid response structure from API',
          data: null
        };
      }
    } catch (error) {
      console.error('Error fetching categories:', error);
      return {
        success: false,
        message: 'Failed to fetch categories from API. Please try again.',
        data: null
      };
    }
  },

  async getSubcategories(category: string, language: string = 'en', activeId: string = '', userId?: string, sessionId?: string): Promise<SubcategoriesResponse> {
    try {
      const finalUserId = getValidUserId(userId);
      const finalSessionId = sessionId || currentSessionId;

      const response = await fetch(`${API_BASE_URL}/subcategories?category=${encodeURIComponent(category)}&lang=${language}&active_id=${activeId}`, {
        method: 'GET',
        headers: {
          'accept': 'application/json',
          'x-user-id': finalUserId,
          'x-session-id': finalSessionId
        }
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      
      // Handle the API response structure
      // Map the actual API response fields to match what ChatInterface expects
      if (data) {
        return {
          success: true,
          message: `Successfully loaded subcategories for ${category}`,
          data: {
            subcategories: data.subcategories || [],
            sub_category_description: data.sub_category_description || '',
            message_id: data.message_id
          }
        };
      } else {
        return {
          success: false,
          message: 'Invalid response structure from subcategories API',
          data: null
        };
      }
    } catch (error) {
      console.error('Error fetching subcategories:', error);
      return {
        success: false,
        message: `Failed to fetch subcategories for ${category}. Please try again.`,
        data: null
      };
    }
  },

  async getQuestions(category: string, subcategory: string, language: string = 'en', userId?: string, sessionId?: string): Promise<QuestionsResponse> {
    try {
      const finalUserId = getValidUserId(userId);
      const finalSessionId = sessionId || currentSessionId;

      const response = await fetch(`${API_BASE_URL}/questions?category=${encodeURIComponent(category)}&subcategory=${encodeURIComponent(subcategory)}&lang=${language}`, {
        method: 'GET',
        headers: {
          'accept': 'application/json',
          'x-user-id': finalUserId,
          'x-session-id': finalSessionId
        }
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      
      // Handle the API response structure
      if (data && data.description && Array.isArray(data.questions)) {
        return {
          success: true,
          message: `Successfully loaded ${data.questions.length} questions for ${subcategory}`,
          data: {
            description: data.description,
            questions: data.questions,
            message_id: data.message_id
          }
        };
      } else {
        return {
          success: false,
          message: 'Invalid response structure from questions API',
          data: null
        };
      }
    } catch (error) {
      console.error('Error fetching questions:', error);
      return {
        success: false,
        message: `Failed to fetch questions for ${category} - ${subcategory}. Please try again.`,
        data: null
      };
    }
  },

  async getAnswer(question: string, language: string = 'en', userId?: string, sessionId?: string): Promise<AnswerResponse> {
    try {
      const finalUserId = getValidUserId(userId);
      const finalSessionId = sessionId || currentSessionId;

      const response = await fetch(`${API_BASE_URL}/answer?question=${encodeURIComponent(question)}&lang=${language}`, {
        method: 'GET',
        headers: {
          'accept': 'application/json',
          'x-user-id': finalUserId,
          'x-session-id': finalSessionId
        }
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      
      // Handle the API response structure - Updated to match actual API response
      if (data && data.answer_html) {
        return {
          success: true,
          message: 'Successfully retrieved answer',
          data: {
            answer_html: data.answer_html,
            matched_question: data.matched_question || '',
            message_id: data.message_id
          }
        };
      } else {
        return {
          success: false,
          message: 'Invalid response structure from answer API',
          data: null
        };
      }
    } catch (error) {
      console.error('Error fetching answer:', error);
      return {
        success: false,
        message: `Failed to fetch answer for the question. Please try again.`,
        data: null
      };
    }
  },

  // New method for the /ask endpoint
  async askQuestion(question: string, language = 'en', top = 3, userId?: string, sessionId?: string): Promise<AskResponse> {
    try {
      const finalUserId = getValidUserId(userId);
      const finalSessionId = sessionId || currentSessionId;
      console.log('🔥 askQuestion: About to call API with userId:', finalUserId);
      console.log('🔥 askQuestion: sessionStorage.userEmail =', sessionStorage.getItem('userEmail'));

      const response = await fetch(`${API_BASE_URL}/ask`, {
        method: 'POST',
        headers: {
          'accept': 'application/json',
          'x-user-id': finalUserId,
          'x-session-id': finalSessionId,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          question: question,
          lang: language,
          top: top
        })
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();

      // Handle the API response structure
      if (data && data.answer) {
        return {
          success: true,
          message: 'Successfully retrieved answer',
          data: {
            mode: data.mode || 'answer',
            answer: data.answer,
            confidence: data.confidence || 0,
            source: data.source || '',
            message_id: data.message_id
          }
        };
      } else {
        return {
          success: false,
          message: 'Invalid response structure from ask API',
          data: null
        };
      }
    } catch (error) {
      console.error('Error asking question:', error);
      return {
        success: false,
        message: `Failed to get answer for the question. Please try again.`,
        data: null
      };
    }
  },

  // New method for getting suggestions
  async getSuggestions(query: string, lang = 'en', k = 5, userId?: string): Promise<{success: boolean, suggestions: string[]}> {
    try {
      const finalUserId = getValidUserId(userId);
      // URL encode the query parameter
      const encodedQuery = encodeURIComponent(query);

      const response = await fetch(`${API_BASE_URL}/suggest?q=${encodedQuery}&lang=${lang}&k=${k}`, {
        method: 'GET',
        headers: {
          'accept': 'application/json',
          'x-user-id': finalUserId
        }
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();

      // Handle the API response structure
      if (data && Array.isArray(data.items)) {
        return {
          success: true,
          suggestions: data.items
        };
      } else {
        return {
          success: false,
          suggestions: []
        };
      }
    } catch (error) {
      console.error('Error fetching suggestions:', error);
      return {
        success: false,
        suggestions: []
      };
    }
  },

  // New method for getting chat history
  async getHistory(userId?: string, limit = 100, offset = 0): Promise<HistoryResponse> {
    try {
      const finalUserId = getValidUserId(userId);
      console.log('🔥 getHistory: About to call API with userId:', finalUserId);
      console.log('🔥 getHistory: sessionStorage.userEmail =', sessionStorage.getItem('userEmail'));

      const response = await fetch(`${API_BASE_URL}/history?limit=${limit}&offset=${offset}`, {
        method: 'GET',
        headers: {
          'accept': 'application/json',
          'x-user-id': finalUserId
        }
      });

      console.log('🔥 getHistory: Request sent with header x-user-id:', finalUserId);

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();

      // Handle the API response structure - backend returns items directly with limit/offset
      if (data && Array.isArray(data.items)) {
        // Map backend response to frontend expected format
        const mappedItems = data.items.map(item => ({
          session_id: item.session_id,
          title: item.title,
          lang: item.lang || null,
          updated_at: item.updated_utc || item.updated_at || '',
          message_count: 0, // Backend doesn't provide this yet
          last_message_preview: item.title || '' // Use title as preview for now
        }));

        return {
          success: true,
          message: 'Successfully retrieved chat history',
          data: {
            items: mappedItems,
            total: mappedItems.length
          }
        };
      } else {
        return {
          success: false,
          message: 'Invalid response structure from history API',
          data: null
        };
      }
    } catch (error) {
      console.error('Error fetching chat history:', error);
      return {
        success: false,
        message: 'Failed to fetch chat history. Please try again.',
        data: null
      };
    }
  },

  // New method for getting session messages
  async getSessionMessages(sessionId: string, userId?: string, limit = 500): Promise<SessionMessagesResponse> {
    try {
      const finalUserId = getValidUserId(userId);
      console.log('🔥 getSessionMessages: About to call API with userId:', finalUserId);
      console.log('🔥 getSessionMessages: sessionStorage.userEmail =', sessionStorage.getItem('userEmail'));

      const response = await fetch(`${API_BASE_URL}/sessions/${sessionId}/messages?limit=${limit}`, {
        method: 'GET',
        headers: {
          'accept': 'application/json',
          'x-user-id': finalUserId
        }
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();

      // Handle the API response structure
      if (data && Array.isArray(data.items)) {
        return {
          success: true,
          message: 'Successfully retrieved session messages',
          data: {
            items: data.items
          }
        };
      } else {
        return {
          success: false,
          message: 'Invalid response structure from session messages API',
          data: null
        };
      }
    } catch (error) {
      console.error('Error fetching session messages:', error);
      return {
        success: false,
        message: 'Failed to fetch session messages. Please try again.',
        data: null
      };
    }
  },

  // New method for deleting a session
  async deleteSession(sessionId: string, userId?: string): Promise<{success: boolean, message?: string}> {
    try {
      const finalUserId = getValidUserId(userId);

      const response = await fetch(`${API_BASE_URL}/sessions/${sessionId}`, {
        method: 'DELETE',
        headers: {
          'x-user-id': finalUserId
        }
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return {
        success: true,
        message: 'Successfully deleted session'
      };
    } catch (error) {
      console.error('Error deleting session:', error);
      return {
        success: false,
        message: 'Failed to delete session. Please try again.'
      };
    }
  },

  // New method for submitting feedback
  async submitFeedback(messageId: number, rating: number, comments: string = '', userId?: string): Promise<{success: boolean, message?: string}> {
    try {
      const finalUserId = getValidUserId(userId);
      console.log('🔥 submitFeedback: About to call API with userId:', finalUserId);

      const response = await fetch(`${API_BASE_URL}/feedback`, {
        method: 'POST',
        headers: {
          'accept': 'application/json',
          'x-user-id': finalUserId,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          message_id: messageId,
          rating: rating,
          comments: comments
        })
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return {
        success: true,
        message: 'Feedback submitted successfully'
      };
    } catch (error) {
      console.error('Error submitting feedback:', error);
      return {
        success: false,
        message: 'Failed to submit feedback. Please try again.'
      };
    }
  },

  // New method for creating user
  async createUser(user: string, email: string, preferredUsername: string): Promise<CreateUserResponse> {
    try {
      console.log('🔥 createUser: About to call API with user data:', { user, email, preferredUsername });

      const response = await fetch(`${API_BASE_URL}/auth/create_user`, {
        method: 'POST',
        headers: {
          'accept': 'application/json',
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          user: user,
          email: email,
          preferredUsername: preferredUsername
        })
      });

      const data = await response.json();

      // Check for member_inactive error
      if (!response.ok) {
        if (data.detail === 'member_inactive') {
          console.error('🔥 createUser: User is inactive');
          return {
            success: false,
            message: 'member_inactive',
            data: null
          };
        }
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      // Handle the API response structure
      if (data) {
        return {
          success: true,
          message: 'User created successfully',
          data: {
            user_id: data.user_id || user,
            email: data.email || email,
            username: data.username || preferredUsername,
            role: data.role,
            active: data.active ?? 1
          }
        };
      } else {
        return {
          success: false,
          message: 'Invalid response structure from create_user API',
          data: null
        };
      }
    } catch (error) {
      console.error('Error creating user:', error);
      return {
        success: false,
        message: 'Failed to create user. Please try again.',
        data: null
      };
    }
  }
};