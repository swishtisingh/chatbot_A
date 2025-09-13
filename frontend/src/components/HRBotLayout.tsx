import { useState } from "react";
import HRBotHeader from "./HRBotHeader";
import ChatSidebar from "./ChatSidebar";
import WelcomeScreen from "./WelcomeScreen";

const HRBotLayout = () => {
  const [isSidebarExpanded, setIsSidebarExpanded] = useState(true);
  const [selectedLanguage, setSelectedLanguage] = useState("English");

  const toggleSidebar = () => {
    setIsSidebarExpanded(!isSidebarExpanded);
  };

  const handleLanguageChange = (language) => {
    setSelectedLanguage(language);
  };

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
        <HRBotHeader/>

        <main className="flex-1 relative flex flex-col overflow-hidden bg-gray-50">
          <WelcomeScreen selectedLanguage={selectedLanguage} />
        </main>
      </div>
    </div>
  );
};

export default HRBotLayout;