import { useState } from "react";
import HRBotHeader from "./HRBotHeader";
import ChatSidebar from "./ChatSidebar";
import WelcomeScreen from "./WelcomeScreen";
import ChatInterface from "./ChatInterface";

const HRBotLayout = () => {
  const [isSidebarExpanded, setIsSidebarExpanded] = useState(true);

  const toggleSidebar = () => {
    setIsSidebarExpanded(!isSidebarExpanded);
  };

  return (
    <div className="h-screen bg-white flex">
      {/* Left Sidebar - Always visible with variable width */}
      <ChatSidebar isExpanded={isSidebarExpanded} onToggle={toggleSidebar} />
      
      {/* Main Content Area - Header + Content */}
      <div className="flex-1 flex flex-col h-full min-w-0">
        <HRBotHeader/>
        
        <main className="flex-1 relative flex flex-col overflow-hidden bg-gray-50">
          <WelcomeScreen />
          <ChatInterface />
        </main>
      </div>
    </div>
  );
};

export default HRBotLayout;