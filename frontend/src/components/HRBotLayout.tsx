import { useState } from "react";
import HRBotHeader from "./HRBotHeader";
import ChatSidebar from "./ChatSidebar";
import WelcomeScreen from "./WelcomeScreen";
import LoginPage from "./LoginPage";

const HRBotLayout = () => {
  const [isSidebarExpanded, setIsSidebarExpanded] = useState(true);
  const [selectedLanguage, setSelectedLanguage] = useState("English");
  const [isAuthenticated, setIsAuthenticated] = useState(false);

  const toggleSidebar = () => {
    setIsSidebarExpanded(!isSidebarExpanded);
  };

  const handleLanguageChange = (language) => {
    setSelectedLanguage(language);
  };

  const handleLogin = () => {
    setIsAuthenticated(true);
  };

  const handleLogout = () => {
    setIsAuthenticated(false);
  };

  // Show login page if not authenticated
  if (!isAuthenticated) {
    return <LoginPage onLogin={handleLogin} selectedLanguage={selectedLanguage} onLanguageChange={handleLanguageChange} />;
  }

  return (
    <div className="h-screen bg-white flex">
      {/* Left Sidebar - Always visible with variable width */}
      <ChatSidebar
        isExpanded={isSidebarExpanded}
        onToggle={toggleSidebar}
        selectedLanguage={selectedLanguage}
        onLanguageChange={handleLanguageChange}
      />

      {/* Main Content Area - Header + Content */}
      <div className="flex-1 flex flex-col h-full min-w-0">
        <HRBotHeader onLogout={handleLogout} selectedLanguage={selectedLanguage} />

        <main className="flex-1 relative flex flex-col overflow-hidden bg-gray-50">
          <WelcomeScreen selectedLanguage={selectedLanguage} />
        </main>
      </div>
    </div>
  );
};

export default HRBotLayout;