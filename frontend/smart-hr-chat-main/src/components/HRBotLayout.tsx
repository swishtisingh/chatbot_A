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
    <div className="h-screen bg-chat-bg flex flex-col">
      <HRBotHeader onMenuClick={toggleSidebar} />
      
      <div className="flex flex-1 overflow-hidden">
        <ChatSidebar isOpen={isSidebarOpen} onClose={closeSidebar} />
        
        {/* Main Content Area */}
        <main className="flex-1 relative flex flex-col lg:pl-0">
          <WelcomeScreen />
          <ChatInterface />
        </main>
      </div>
    </div>
  );
};

export default HRBotLayout;