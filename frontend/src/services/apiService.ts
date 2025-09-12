const API_BASE_URL = 'http://localhost:8000';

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
    description?: string;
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
      // Adjust this based on your actual API response structure
      if (data) {
        return {
          success: true,
          message: `Successfully loaded subcategories for ${category}`,
          data: {
            subcategories: data.subcategories || data.items || data.data || [],
            description: data.description || data.message || ''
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
  }
};