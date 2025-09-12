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
  }
};