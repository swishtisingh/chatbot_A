import { useState } from "react";
import HRBotHeader from "./HRBotHeader";
import ChatSidebar from "./ChatSidebar";
import WelcomeScreen from "./WelcomeScreen";
import ChatInterface from "./ChatInterface";

const HRBotLayout = () => {
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);

  const toggleSidebar = () => {
    setIsSidebarOpen(!isSidebarOpen);
  };

  const closeSidebar = () => {
    setIsSidebarOpen(false);
  };

  return (
    <div className="h-screen bg-chat-bg flex">
      {/* Left Sidebar - Conditional Width */}
      <div className={`transition-all duration-200 ease-in-out ${isSidebarOpen ? 'w-64' : 'w-0'} overflow-hidden`}>
        <ChatSidebar isOpen={isSidebarOpen} onClose={closeSidebar} />
      </div>
      
      {/* Main Content Area - Header + Content */}
      <div className="flex-1 flex flex-col h-full min-w-0">
        <HRBotHeader onMenuClick={toggleSidebar} />
        
        <main className="flex-1 relative flex flex-col overflow-hidden">
          <WelcomeScreen />
          <ChatInterface />
        </main>
      </div>
    </div>
  );
};

export default HRBotLayout;