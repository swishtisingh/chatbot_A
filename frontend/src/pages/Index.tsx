import { useState } from 'react';
import LoginPage from '@/components/LoginPage';
import HRBotLayout from "@/components/HRBotLayout";

const Index = ({
  onLogin = () => {},
  onLogout = () => {},
  isAuthenticated = false,
}) => {
  const [selectedLanguage, setSelectedLanguage] = useState('Japanese');

  const handleLanguageChange = (language) => {
    setSelectedLanguage(language);
  };

  // If authenticated, show the main chatbot app
  if (isAuthenticated) {
    return (
      <HRBotLayout
        selectedLanguage={selectedLanguage}
        onLanguageChange={handleLanguageChange}
        onLogout={onLogout}
      />
    );
  }

  // If not authenticated, show the login page
  return (
    <LoginPage
      onLogin={onLogin}
      selectedLanguage={selectedLanguage}
      onLanguageChange={handleLanguageChange}
    />
  );
};

export default Index;
