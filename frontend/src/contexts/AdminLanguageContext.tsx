import React, { createContext, useContext, useState, ReactNode } from 'react';

interface AdminLanguageContextType {
  selectedLanguage: string;
  setSelectedLanguage: (language: string) => void;
}

const AdminLanguageContext = createContext<AdminLanguageContextType | undefined>(undefined);

interface AdminLanguageProviderProps {
  children: ReactNode;
}

export const AdminLanguageProvider: React.FC<AdminLanguageProviderProps> = ({ children }) => {
  const [selectedLanguage, setSelectedLanguage] = useState("English");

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
