import { useState, useEffect, useRef } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import axios from "axios";
import HRBotHeader from "./HRBotHeader";
import ChatSidebar from "./ChatSidebar";
import WelcomeScreen from "./WelcomeScreen";
import LoginPage from "./LoginPage";
import { createNewSession, setCurrentSessionId, apiService } from "@/services/apiService";
import { useUrlProtection } from "@/hooks/useUrlProtection";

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
  const [selectedLanguage, setSelectedLanguage] = useState("Japanese");
  const [isAuthenticated, setIsAuthenticated] = useState(() => {
    // Check localStorage for authentication state on component mount
    return localStorage.getItem('isAuthenticated') === 'true';
  });
  const [isCheckingAuth, setIsCheckingAuth] = useState(true);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const welcomeScreenRef = useRef<WelcomeScreenRef>();
  const sidebarRef = useRef<SidebarRef>();

  // Handle logout
  const handleLogoutInternal = () => {
    setIsAuthenticated(false);
    // Clear all storage including authorized path
    localStorage.clear();
    sessionStorage.clear();
    setActiveSessionId(null);
    setCurrentSessionId('');
    console.log('🔴 User logged out - all session data cleared');
  };

  // Protect against manual URL changes (but NOT for admin routes)
  const isOnAdminRoute = location.pathname.startsWith('/admin');
  const { safeNavigate } = useUrlProtection({
    isAuthenticated: isAuthenticated && !isOnAdminRoute, // Disable URL protection when on admin routes
    onLogout: handleLogoutInternal,
  });

  // Check OAuth authentication on mount only if localStorage says we're authenticated
  useEffect(() => {
    const checkOAuthAuthentication = async () => {
      try {
        // Check if running on localhost
        const isLocalDev = window.location.hostname === 'localhost' ||
                          window.location.hostname === '127.0.0.1';

        // Only check userinfo if localStorage indicates we were authenticated
        const wasAuthenticated = localStorage.getItem('isAuthenticated') === 'true';

        if (!wasAuthenticated) {
          // Not previously authenticated, don't check (will get 401)
          setIsAuthenticated(false);
          setIsCheckingAuth(false);
          return;
        }

        // If localhost, skip userinfo API but still call create_user with local data
        if (isLocalDev) {
          console.log("HRBotLayout: Localhost detected - bypassing userinfo API, using local data");

          // Use cached data if available, otherwise set fallback
          let userData = null;
          const storedUserData = sessionStorage.getItem('userData');

          if (storedUserData) {
            console.log("HRBotLayout: Using cached userData");
            userData = JSON.parse(storedUserData);
          } else {
            console.log("HRBotLayout: Setting fallback userData for local dev");
            userData = {
              user: 'local-dev-user',
              email: 'local-dev-user-id',
              preferredUsername: 'admin@localhost'
            };
            sessionStorage.setItem('userEmail', 'local-dev-user-id');
            sessionStorage.setItem('userinfo', 'admin@localhost');
            sessionStorage.setItem('userData', JSON.stringify(userData));
          }

          // Call create_user API with local data
          try {
            const createUserResponse = await apiService.createUser(
              userData.user || userData.sub || '',
              userData.email || '',
              userData.preferredUsername || ''
            );

            // For localhost, always assign super_admin role
            const role = 'super_admin';
            sessionStorage.setItem('userRole', role);
            console.log('HRBotLayout: Local dev - User role set to super_admin');
          } catch (createUserError) {
            console.error("HRBotLayout: Failed to create user, but continuing with authentication:", createUserError);
            // Even if API fails, set super_admin role for local dev
            sessionStorage.setItem('userRole', 'super_admin');
            console.log('HRBotLayout: Local dev - User role set to super_admin (fallback)');
          }

          setIsAuthenticated(true);
          localStorage.setItem('isAuthenticated', 'true');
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

            // Store full user data
            sessionStorage.setItem('userData', JSON.stringify(response.data));

            // Call create_user API after successfully fetching userinfo
            try {
              const createUserResponse = await apiService.createUser(
                response.data.user || response.data.sub || '',
                response.data.email || '',
                response.data.preferredUsername || ''
              );

              // Store role in session storage (even if null)
              if (createUserResponse.success && createUserResponse.data) {
                const role = createUserResponse.data.role ?? null;
                sessionStorage.setItem('userRole', role === null ? '' : role);
                console.log('User role stored in session storage:', role);
              }
            } catch (createUserError) {
              console.error("Failed to create user, but continuing with authentication:", createUserError);
              // Continue with authentication even if create_user fails
            }

            setIsAuthenticated(true);
            localStorage.setItem('isAuthenticated', 'true');
          } else {
            // No user data, clear authentication
            setIsAuthenticated(false);
            localStorage.removeItem('isAuthenticated');
          }
        } catch (oauthError) {
          // Not local dev and OAuth failed, clear auth
          setIsAuthenticated(false);
          localStorage.removeItem('isAuthenticated');
          sessionStorage.removeItem('authCompleted');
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

  // Set language based on URL - NOTE: Manual URL changes are blocked by useUrlProtection hook
  useEffect(() => {
    if (isAuthenticated) {
      // Set language based on URL and update page title
      if (location.pathname === "/hr-bot-ja") {
        setSelectedLanguage("Japanese");
        document.title = 'じんじさん - HRチャットボット';
      } else if (location.pathname === "/hr-bot-en") {
        setSelectedLanguage("English");
        document.title = 'Jinji-san - HR Chatbot';
      } else if (location.pathname === "/") {
        // Redirect root path to default Japanese chatbot
        safeNavigate("/hr-bot-ja", { replace: true });
      }
    }
  }, [location.pathname, isAuthenticated, safeNavigate]);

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
      safeNavigate("/hr-bot-ja");
    } else {
      safeNavigate("/hr-bot-en");
    }
  };

  const handleLogin = () => {
    // Clear any old session data from previous sessions
    sessionStorage.removeItem('hr_authorized_path');
    console.log('🟢 Login - cleared old authorized path');

    setIsAuthenticated(true);
    // Route to home page after login (default Japanese)
    safeNavigate("/hr-bot-ja");
  };

  const handleLogout = () => {
    handleLogoutInternal();
    safeNavigate("/login");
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

        <main className="relative flex flex-col overflow-y-auto bg-gray-50" style={{ height: 'calc(100vh - 64px)' }}>
          <WelcomeScreen ref={welcomeScreenRef} selectedLanguage={selectedLanguage} onHistoryUpdate={handleHistoryUpdate} onSessionCreated={handleSessionCreated} />
        </main>
      </div>
    </div>
  );
};

export default HRBotLayout;