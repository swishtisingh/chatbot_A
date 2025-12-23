// Utility functions for sessionStorage operations

// Utility function to get admin email from sessionStorage
export const getAdminEmail = (): string => {
  try {
    const userData = sessionStorage.getItem('userData');
    if (userData) {
      const parsed = JSON.parse(userData);
      return parsed.preferredUsername || '';
    }
  } catch (error) {
    console.error('Error parsing userData from sessionStorage:', error);
  }
  return '';
};

// Utility function to get user role from sessionStorage
export const getUserRole = (): string => {
  return sessionStorage.getItem('userRole') || '';
};

// Utility function to get user ID from sessionStorage
export const getUserId = (): string => {
  return sessionStorage.getItem('userEmail') || '';
};

// Utility function to get user info from sessionStorage
export const getUserInfo = (): string => {
  return sessionStorage.getItem('userinfo') || '';
};

// Utility function to get complete user data from sessionStorage
export const getUserData = (): any => {
  try {
    const userData = sessionStorage.getItem('userData');
    if (userData) {
      return JSON.parse(userData);
    }
  } catch (error) {
    console.error('Error parsing userData from sessionStorage:', error);
  }
  return null;
};

// Utility function to get user active status from sessionStorage
export const getUserActiveStatus = (): number => {
  const isActive = sessionStorage.getItem('isUserActive');
  return isActive ? parseInt(isActive, 10) : 1;
};
