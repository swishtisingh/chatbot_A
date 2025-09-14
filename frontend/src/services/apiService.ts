const API_BASE_URL = process.env.NODE_ENV === "development" 
  ? "http://localhost:8000"
  : "/api";

// Type definition for better TypeScript support (optional)
interface ApiResponse {
  success: boolean;
  message?: string;
  data?: {
    global_description: string;
    categories: string[];
  } | null;
}

interface SubcategoriesResponse {
  success: boolean;
  message?: string;
  data?: {
    subcategories: string[];
    sub_category_description?: string;
  } | null;
}

interface QuestionsResponse {
  success: boolean;
  message?: string;
  data?: {
    description: string;
    questions: string[];
  } | null;
}

interface AnswerResponse {
  success: boolean;
  message?: string;
  data?: {
    answer_html: string;
    matched_question: string;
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
  } | null;
}

export const apiService = {
  async getCategories(): Promise<ApiResponse> {
    try {
      const response = await fetch(`${API_BASE_URL}/categories`, {
        method: 'GET',
        headers: {
          'Content-Type': 'application/json'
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
            categories: data.categories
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

  async getSubcategories(category: string): Promise<SubcategoriesResponse> {
    try {
      // URL encode the category parameter
      const encodedCategory = encodeURIComponent(category);
      
      const response = await fetch(`${API_BASE_URL}/subcategories?category=${encodedCategory}`, {
        method: 'GET',
        headers: {
          'Accept': 'application/json, text/plain, */*',
          'Accept-Language': 'en-US,en;q=0.9',
          'Connection': 'keep-alive',
          'Origin': 'http://localhost:3001',
          'Referer': 'http://localhost:3001/',
          'Sec-Fetch-Dest': 'empty',
          'Sec-Fetch-Mode': 'cors',
          'Sec-Fetch-Site': 'same-site',
          'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36'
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
            sub_category_description: data.sub_category_description || ''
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

  async getQuestions(category: string, subcategory: string): Promise<QuestionsResponse> {
    try {
      // URL encode both parameters
      const encodedCategory = encodeURIComponent(category);
      const encodedSubcategory = encodeURIComponent(subcategory);
      
      const response = await fetch(`${API_BASE_URL}/questions?category=${encodedCategory}&subcategory=${encodedSubcategory}`, {
        method: 'GET',
        headers: {
          'Accept': 'application/json, text/plain, */*',
          'Accept-Language': 'en-US,en;q=0.9',
          'Connection': 'keep-alive',
          'Origin': 'http://localhost:3001',
          'Referer': 'http://localhost:3001/',
          'Sec-Fetch-Dest': 'empty',
          'Sec-Fetch-Mode': 'cors',
          'Sec-Fetch-Site': 'same-site',
          'Sec-GPC': '1',
          'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36',
          'sec-ch-ua': '"Not;A=Brand";v="99", "Brave";v="139", "Chromium";v="139"',
          'sec-ch-ua-mobile': '?0',
          'sec-ch-ua-platform': '"Windows"'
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
            questions: data.questions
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

  async getAnswer(question: string): Promise<AnswerResponse> {
    try {
      // URL encode the question parameter
      const encodedQuestion = encodeURIComponent(question);
      
      const response = await fetch(`${API_BASE_URL}/answer?question=${encodedQuestion}`, {
        method: 'GET',
        headers: {
          'Accept': 'application/json, text/plain, */*',
          'Accept-Language': 'en-US,en;q=0.9',
          'Connection': 'keep-alive',
          'Origin': 'http://localhost:3001',
          'Referer': 'http://localhost:3001/',
          'Sec-Fetch-Dest': 'empty',
          'Sec-Fetch-Mode': 'cors',
          'Sec-Fetch-Site': 'same-site',
          'Sec-GPC': '1',
          'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36',
          'sec-ch-ua': '"Not;A=Brand";v="99", "Brave";v="139", "Chromium";v="139"',
          'sec-ch-ua-mobile': '?0',
          'sec-ch-ua-platform': '"Windows"'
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
            matched_question: data.matched_question || ''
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
  async askQuestion(question: string, language = 'en', top = 3): Promise<AskResponse> {
    try {
      const response = await fetch(`${API_BASE_URL}/ask`, {
        method: 'POST',
        headers: {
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
            source: data.source || ''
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
  async getSuggestions(query: string, k = 5): Promise<{success: boolean, suggestions: string[]}> {
    try {
      // URL encode the query parameter
      const encodedQuery = encodeURIComponent(query);
      
      const response = await fetch(`${API_BASE_URL}/suggest?q=${encodedQuery}&k=${k}`, {
        method: 'GET',
        headers: {
          'Accept': 'application/json, text/plain, */*',
          'Accept-Language': 'en-US,en;q=0.9',
          'Connection': 'keep-alive',
          'Origin': 'http://localhost:3001',
          'Referer': 'http://localhost:3001/',
          'Sec-Fetch-Dest': 'empty',
          'Sec-Fetch-Mode': 'cors',
          'Sec-Fetch-Site': 'same-site',
          'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36'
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
  }
};