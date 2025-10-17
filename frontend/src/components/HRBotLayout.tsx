import { useState, useEffect, useRef } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import axios from "axios";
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
  const [isCheckingAuth, setIsCheckingAuth] = useState(true);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const welcomeScreenRef = useRef<WelcomeScreenRef>();
  const sidebarRef = useRef<SidebarRef>();

  // Check OAuth authentication on mount only if localStorage says we're authenticated
  useEffect(() => {
    const checkOAuthAuthentication = async () => {
      try {
        // Only check userinfo if localStorage indicates we were authenticated
        const wasAuthenticated = localStorage.getItem('isAuthenticated') === 'true';

        if (!wasAuthenticated) {
          // Not previously authenticated, don't check (will get 401)
          setIsAuthenticated(false);
          setIsCheckingAuth(false);
          return;
        }

        // Try to fetch user info to verify authentication still valid
        try {
          const response = await axios.get('/oauth2/userinfo');
          if (response.data) {
            // User is authenticated via OAuth
            console.log("OAuth authenticated:", response.data);

            // Get display email from 'preferredUsername' and user_id from 'email' field
            const displayEmail = response.data.preferredUsername;
            const userId = response.data.email; // This is actually the user_id (UUID)

            // Store display email in 'userinfo' and user_id in 'userEmail'
            if (displayEmail) {
              sessionStorage.setItem('userinfo', displayEmail);
            }
            if (userId) {
              sessionStorage.setItem('userEmail', userId);
              console.log("Setting userEmail to:", userId);
            }

            setIsAuthenticated(true);
            localStorage.setItem('isAuthenticated', 'true');
          } else {
            // No user data, clear authentication
            setIsAuthenticated(false);
            localStorage.removeItem('isAuthenticated');
          }
        } catch (oauthError) {
          // OAuth not available, check if we're on localhost for fallback
          const isLocalDev = window.location.hostname === 'localhost' ||
                            window.location.hostname === '127.0.0.1';

          if (isLocalDev) {
            console.log("OAuth not available on localhost, using fallback");
            // In local dev, only set fallback if no userEmail exists
            const currentUserEmail = sessionStorage.getItem('userEmail');
            if (!currentUserEmail) {
              console.log("HRBotLayout: Setting fallback userEmail for local dev");
              sessionStorage.setItem('userEmail', 'local-dev-user-id');
            } else {
              console.log("HRBotLayout: Keeping existing userEmail:", currentUserEmail);
            }
          } else {
            // Not local dev and OAuth failed, clear auth
            setIsAuthenticated(false);
            localStorage.removeItem('isAuthenticated');
            sessionStorage.removeItem('authCompleted');
          }
        }
      } catch (error) {
        // User not authenticated via OAuth or session expired
        console.log("Not OAuth authenticated or session expired");
        setIsAuthenticated(false);
        localStorage.removeItem('isAuthenticated');
        sessionStorage.removeItem('authCompleted');
      } finally {
        setIsCheckingAuth(false);
      }
    };

    checkOAuthAuthentication();
  }, []);

  // Persist authentication state to localStorage
  useEffect(() => {
    if (!isCheckingAuth) {
      localStorage.setItem('isAuthenticated', isAuthenticated.toString());
    }
  }, [isAuthenticated, isCheckingAuth]);

  // Set language based on URL and protect against manual URL changes
  useEffect(() => {
    // If authenticated and URL changes manually (not to allowed paths), logout
    if (isAuthenticated) {
      const allowedPaths = ["/", "/hr-bot-ja", "/hr-bot-en", "/admin", "/login"];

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
      } else if (location.pathname === "/") {
        // Redirect root path to default English chatbot
        navigate("/hr-bot-en", { replace: true });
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

  // Removed: Session creation moved to input click handler in ChatInterface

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

    // Session creation removed - will be created when user clicks input box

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

    // Only update these states when loading is complete
    if (!sessionData.isLoading) {
      // Track the currently displayed session in state
      setActiveSessionId(sessionData.sessionId);
      // Set the session ID in apiService so all subsequent API calls use this session
      setCurrentSessionId(sessionData.sessionId);
      // Update sidebar with selected session
      if (sidebarRef.current && sidebarRef.current.setSelectedSession) {
        sidebarRef.current.setSelectedSession(sessionData.sessionId);
      }
    }

    // Close mobile sidebar if open
    if (isMobile && !sessionData.isLoading) {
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

  const handleSessionCreated = (sessionId: string) => {
    // Update the active session ID
    setActiveSessionId(sessionId);
    // Update sidebar with the new session
    if (sidebarRef.current && sidebarRef.current.setSelectedSession) {
      sidebarRef.current.setSelectedSession(sessionId);
    }
  };

  // Show loading or nothing while checking authentication
  if (isCheckingAuth) {
    return (
      <div className="h-screen flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600 mx-auto"></div>
          <p className="mt-4 text-gray-600">Checking authentication...</p>
        </div>
      </div>
    );
  }

  // Show login page if not authenticated
  if (!isAuthenticated) {
    return <LoginPage onLogin={handleLogin} selectedLanguage={selectedLanguage} onLanguageChange={handleLanguageChange} />;
  }

  // If on admin path, don't render the chatbot layout (AdminLayout will handle it)
  if (location.pathname.startsWith('/admin')) {
    return null;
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

        <main className="relative flex flex-col overflow-y-auto bg-gray-50" style={{ height: 'calc(100vh - 100px)' }}>
          <WelcomeScreen ref={welcomeScreenRef} selectedLanguage={selectedLanguage} onHistoryUpdate={handleHistoryUpdate} onSessionCreated={handleSessionCreated} />
        </main>
      </div>
    </div>
  );
};

export default HRBotLayout;