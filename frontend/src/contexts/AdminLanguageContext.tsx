import React, { createContext, useContext, useState, ReactNode, useEffect } from 'react';

interface AdminLanguageContextType {
  selectedLanguage: string;
  setSelectedLanguage: (language: string) => void;
}

const AdminLanguageContext = createContext<AdminLanguageContextType | undefined>(undefined);

interface AdminLanguageProviderProps {
  children: ReactNode;
}

export const AdminLanguageProvider: React.FC<AdminLanguageProviderProps> = ({ children }) => {
  // Initialize from localStorage, default to Japanese to match chatbot default
  const [selectedLanguage, setSelectedLanguageState] = useState(() => {
    return localStorage.getItem('appLanguage') || 'Japanese';
  });

  // Sync language changes to localStorage
  const setSelectedLanguage = (language: string) => {
    setSelectedLanguageState(language);
    localStorage.setItem('appLanguage', language);
  };

  // Listen for storage changes from other tabs/windows or from chatbot
  useEffect(() => {
    const handleStorageChange = (e: StorageEvent) => {
      if (e.key === 'appLanguage' && e.newValue) {
        setSelectedLanguageState(e.newValue);
      }
    };

    // Listen for changes in the same window (from chatbot)
    const handleLanguageChange = () => {
      const newLanguage = localStorage.getItem('appLanguage');
      if (newLanguage && newLanguage !== selectedLanguage) {
        setSelectedLanguageState(newLanguage);
      }
    };

    window.addEventListener('storage', handleStorageChange);
    window.addEventListener('languageChange', handleLanguageChange);

    return () => {
      window.removeEventListener('storage', handleStorageChange);
      window.removeEventListener('languageChange', handleLanguageChange);
    };
  }, [selectedLanguage]);

  return (
    <AdminLanguageContext.Provider value={{ selectedLanguage, setSelectedLanguage }}>
      {children}
    </AdminLanguageContext.Provider>
  );
};

export const useAdminLanguage = () => {
  const context = useContext(AdminLanguageContext);
  if (context === undefined) {
    throw new Error('useAdminLanguage must be used within an AdminLanguageProvider');
  }
  return context;
};
