import { useState, useEffect, useRef } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import HRBotHeader from "./HRBotHeader";
import ChatSidebar from "./ChatSidebar";
import WelcomeScreen from "./WelcomeScreen";
import LoginPage from "./LoginPage";
import { createNewSession, setCurrentSessionId } from "@/services/apiService";

interface WelcomeScreenRef {
  loadSessionMessages: (sessionData: any) => void;
}

interface SidebarRef {
  refreshHistory: () => void;
  setSelectedSession: (sessionId: string | null) => void;
}

const HRBotLayout = () => {

  console.log('HRBotLayout');

  const navigate = useNavigate();
  const location = useLocation();
  const [isSidebarExpanded, setIsSidebarExpanded] = useState(true);
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);
  const [isMobile, setIsMobile] = useState(false);
  const [selectedLanguage, setSelectedLanguage] = useState("English");
  const [isAuthenticated, setIsAuthenticated] = useState(() => {
    // Check localStorage for authentication state on component mount
    return localStorage.getItem('isAuthenticated') === 'true';
  });
  const [activeSessionId, setActiveSessionId] = useState(null);
  const welcomeScreenRef = useRef<WelcomeScreenRef>();
  const sidebarRef = useRef<SidebarRef>();

  // Persist authentication state to localStorage
  useEffect(() => {
    localStorage.setItem('isAuthenticated', isAuthenticated.toString());
  }, [isAuthenticated]);

  // Set language based on URL and protect against manual URL changes
  useEffect(() => {
    // If authenticated and URL changes manually (not to allowed paths), logout
    if (isAuthenticated) {
      const allowedPaths = ["/hr-bot-ja", "/hr-bot-en"];

      if (!allowedPaths.includes(location.pathname)) {
        // User manually changed URL to unauthorized path, logout
        setIsAuthenticated(false);
        localStorage.removeItem('isAuthenticated');
        setActiveSessionId(null);
        setCurrentSessionId('');
        navigate("/login");
        return;
      }

      // Set language based on valid URL and update page title
      if (location.pathname === "/hr-bot-ja") {
        setSelectedLanguage("Japanese");
        document.title = 'じんじさん - HRチャットボット';
      } else if (location.pathname === "/hr-bot-en") {
        setSelectedLanguage("English");
        document.title = 'Jinji-san - HR Chatbot';
      }
    } else if (location.pathname !== "/login" && location.pathname !== "/") {
      // If not authenticated and trying to access protected routes, redirect to login
      navigate("/login");
    }
  }, [location.pathname, isAuthenticated, navigate]);

  // Check if device is mobile
  useEffect(() => {
    const checkMobile = () => {
      const isMobileDevice = window.innerWidth < 640;
      setIsMobile(isMobileDevice);
      if (isMobileDevice) {
        setIsSidebarExpanded(false);
      }
    };

    checkMobile();
    window.addEventListener('resize', checkMobile);
    return () => window.removeEventListener('resize', checkMobile);
  }, []);

  // Create a new session on page load
  useEffect(() => {
    const initializeSession = async () => {
      const sessionResponse = await createNewSession();
      if (sessionResponse.success) {
        console.log('Initial session created:', sessionResponse.sessionId);
      } else {
        console.error('Failed to create initial session:', sessionResponse.message);
      }
    };

    // Only create session if authenticated
    if (isAuthenticated) {
      initializeSession();
    }
  }, [isAuthenticated]);

  const toggleSidebar = () => {
    if (isMobile) {
      setIsMobileSidebarOpen(!isMobileSidebarOpen);
    } else {
      setIsSidebarExpanded(!isSidebarExpanded);
    }
  };

  const handleLanguageChange = (language) => {
    // Reset the chat to welcome screen
    if (window.resetWelcomeScreen) {
      window.resetWelcomeScreen();
    }
    setActiveSessionId(null);
    setCurrentSessionId('');
    if (sidebarRef.current && sidebarRef.current.setSelectedSession) {
      sidebarRef.current.setSelectedSession(null);
    }

    // Create a new session
    const initializeNewSession = async () => {
      const sessionResponse = await createNewSession();
      if (sessionResponse.success) {
        console.log('New session created after language change:', sessionResponse.sessionId);
      }
    };
    initializeNewSession();

    // Update URL based on language
    if (language === "Japanese") {
      navigate("/hr-bot-ja");
    } else {
      navigate("/hr-bot-en");
    }
  };

  const handleLogin = () => {
    setIsAuthenticated(true);
    // Route to home page after login (default English)
    navigate("/hr-bot-en");
  };

  const handleLogout = () => {
    setIsAuthenticated(false);
    localStorage.removeItem('isAuthenticated');
    navigate("/login");
  };

  const handleChatSelect = (sessionData) => {
    // Load the session messages into the chat interface
    if (welcomeScreenRef.current && welcomeScreenRef.current.loadSessionMessages) {
      welcomeScreenRef.current.loadSessionMessages(sessionData);
    }
    // Track the currently displayed session in state
    setActiveSessionId(sessionData.sessionId);
    // Set the session ID in apiService so all subsequent API calls use this session
    setCurrentSessionId(sessionData.sessionId);
    // Update sidebar with selected session
    if (sidebarRef.current && sidebarRef.current.setSelectedSession) {
      sidebarRef.current.setSelectedSession(sessionData.sessionId);
    }
    // Close mobile sidebar if open
    if (isMobile) {
      setIsMobileSidebarOpen(false);
    }
  };

  const handleChatDelete = (deletedSessionId) => {
    // If the deleted chat is currently being displayed, reset to welcome screen
    if (activeSessionId === deletedSessionId) {
      if (window.resetWelcomeScreen) {
        window.resetWelcomeScreen();
      }
      setActiveSessionId(null);
      // Clear the session ID in apiService
      setCurrentSessionId('');
      // Clear selected session in sidebar
      if (sidebarRef.current && sidebarRef.current.setSelectedSession) {
        sidebarRef.current.setSelectedSession(null);
      }
    }
  };

  const handleHistoryUpdate = () => {
    // Trigger history refresh in sidebar
    if (sidebarRef.current && sidebarRef.current.refreshHistory) {
      sidebarRef.current.refreshHistory();
    }
  };

  // Show login page if not authenticated
  if (!isAuthenticated) {
    return <LoginPage onLogin={handleLogin} selectedLanguage={selectedLanguage} onLanguageChange={handleLanguageChange} />;
  }

  return (
    <div className="h-screen bg-white flex">
      {/* Left Sidebar - Desktop: Always visible, Mobile: Overlay when open */}
      {!isMobile && (
        <ChatSidebar
          ref={sidebarRef}
          isExpanded={isSidebarExpanded}
          onToggle={toggleSidebar}
          selectedLanguage={selectedLanguage}
          onLanguageChange={handleLanguageChange}
          isMobile={false}
          onChatSelect={handleChatSelect}
          onChatDelete={handleChatDelete}
        />
      )}

      {/* Mobile Sidebar Overlay */}
      {isMobile && isMobileSidebarOpen && (
        <>
          <div
            className="fixed inset-0 bg-black bg-opacity-50 z-40"
            onClick={() => setIsMobileSidebarOpen(false)}
          />
          <div className="fixed left-0 top-0 h-full z-50" style={{zIndex:'51'}}>
            <ChatSidebar
              ref={sidebarRef}
              isExpanded={true}
              onToggle={toggleSidebar}
              selectedLanguage={selectedLanguage}
              onLanguageChange={handleLanguageChange}
              isMobile={true}
              onChatSelect={handleChatSelect}
              onChatDelete={handleChatDelete}
            />
          </div>
        </>
      )}

      {/* Main Content Area - Header + Content */}
      <div className="flex-1 flex flex-col h-full min-w-0">
        <HRBotHeader
          onMenuClick={toggleSidebar}
          onLogout={handleLogout}
          selectedLanguage={selectedLanguage}
          showMobileMenu={isMobile}
        />

        <main className="flex-1 relative flex flex-col overflow-hidden bg-gray-50">
          <WelcomeScreen ref={welcomeScreenRef} selectedLanguage={selectedLanguage} onHistoryUpdate={handleHistoryUpdate} />
        </main>
      </div>
    </div>
  );
};

export default HRBotLayout;