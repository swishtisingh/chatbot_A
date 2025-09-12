const API_BASE_URL = 'http://localhost:8000';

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
      
      return {
        success: true,
        message: `I found ${data.length || 0} categories available. Here are the available categories: ${Array.isArray(data) ? data.map(cat => cat.name || cat.title || cat).join(', ') : 'Loading categories...'}`,
        data: data
      };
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