import { useState, useEffect, useRef } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import axios from "axios";
import HRBotHeader from "./HRBotHeader";
import ChatSidebar from "./ChatSidebar";
import WelcomeScreen from "./WelcomeScreen";
import LoginPage from "./LoginPage";
import { createNewSession, setCurrentSessionId, apiService } from "@/services/apiService";
import { useUrlProtection } from "@/hooks/useUrlProtection";
import { useTranslation } from "@/utils/translations";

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
  const [selectedLanguage, setSelectedLanguage] = useState(() => {
    // Initialize from localStorage, default to Japanese
    return localStorage.getItem('appLanguage') || 'Japanese';
  });
  const { t } = useTranslation(selectedLanguage);
  const [isAuthenticated, setIsAuthenticated] = useState(() => {
    // Check localStorage for authentication state on component mount
    return localStorage.getItem('isAuthenticated') === 'true';
  });
  const [isCheckingAuth, setIsCheckingAuth] = useState(true);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const welcomeScreenRef = useRef<WelcomeScreenRef>();
  const sidebarRef = useRef<SidebarRef>();

  const clearAllCookies = () => {
    // Get all cookies and delete them
    const cookies = document.cookie.split(";");

    for (let i = 0; i < cookies.length; i++) {
      const cookie = cookies[i];
      const eqPos = cookie.indexOf("=");
      const name = eqPos > -1 ? cookie.substr(0, eqPos).trim() : cookie.trim();

      // Delete cookie for current domain
      document.cookie = name + "=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/";

      // Delete cookie for parent domain
      const domain = window.location.hostname;
      document.cookie = name + "=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/;domain=" + domain;

      // Delete cookie for parent domain with leading dot
      document.cookie = name + "=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/;domain=." + domain;
    }
  };

  // Handle logout
  const handleLogoutInternal = () => {
    setIsAuthenticated(false);
    setActiveSessionId(null);
    setCurrentSessionId('');

    // Clear all storage including authorized path and auth flags
    localStorage.clear();
    sessionStorage.clear();

    // Clear all cookies to ensure Microsoft session is terminated
    clearAllCookies();

    console.log('🔴 User logged out - all session data and cookies cleared');

    // Redirect to OAuth2 logout to clear the OAuth session
    // This will log out from Microsoft and redirect back to login page
    window.location.href = `/oauth2/sign_out?rd=${encodeURIComponent('/login')}`;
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

            // Check if user is inactive (from API error response)
            if (!createUserResponse.success && createUserResponse.message === 'member_inactive') {
              console.log('HRBotLayout: User is inactive (API returned member_inactive), blocking access');
              // Clear auth state
              sessionStorage.clear();
              localStorage.clear();
              setIsAuthenticated(false);
              setIsCheckingAuth(false);
              alert('Your account is inactive. Please contact your administrator for access.');
              return;
            }

            // Store role and active status from API response
            if (createUserResponse.success && createUserResponse.data) {
              const role = createUserResponse.data.role ?? null;
              const isActive = createUserResponse.data.active ?? 1;
              sessionStorage.setItem('userRole', role === null ? '' : role);
              sessionStorage.setItem('isUserActive', String(isActive));
              console.log('HRBotLayout: Local dev - User role set to:', role);
              console.log('HRBotLayout: Local dev - User active status set to:', isActive);

              // Check if user is inactive (from active field)
              if (isActive === 0) {
                console.log('HRBotLayout: User is inactive (active=0), blocking access');
                // Clear auth state
                sessionStorage.clear();
                localStorage.clear();
                setIsAuthenticated(false);
                setIsCheckingAuth(false);
                alert('Your account is inactive. Please contact your administrator for access.');
                return;
              }
            } else {
              // Fallback on error
              sessionStorage.setItem('userRole', '');
              sessionStorage.setItem('isUserActive', '1');
              console.log('HRBotLayout: Local dev - User role set to empty (fallback)');
            }
          } catch (createUserError) {
            console.error("HRBotLayout: Failed to create user, but continuing with authentication:", createUserError);
            // Set default values on error
            sessionStorage.setItem('userRole', '');
            sessionStorage.setItem('isUserActive', '1');
            console.log('HRBotLayout: Local dev - User role set to empty (error fallback)');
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

              // Check if user is inactive (from API error response)
              if (!createUserResponse.success && createUserResponse.message === 'member_inactive') {
                console.log('HRBotLayout: User is inactive (API returned member_inactive), blocking access');
                // Clear auth state
                sessionStorage.clear();
                localStorage.clear();
                setIsAuthenticated(false);
                setIsCheckingAuth(false);
                alert('Your account is inactive. Please contact your administrator for access.');
                return;
              }

              // Store role and active status in session storage (even if null)
              if (createUserResponse.success && createUserResponse.data) {
                const role = createUserResponse.data.role ?? null;
                const isActive = createUserResponse.data.active ?? 1;
                sessionStorage.setItem('userRole', role === null ? '' : role);
                sessionStorage.setItem('isUserActive', String(isActive));
                console.log('User role stored in session storage:', role);
                console.log('User active status stored in session storage:', isActive);

                // Check if user is inactive (from active field)
                if (isActive === 0) {
                  console.log('HRBotLayout: User is inactive (active=0), blocking access');
                  // Clear auth state
                  sessionStorage.clear();
                  localStorage.clear();
                  setIsAuthenticated(false);
                  setIsCheckingAuth(false);
                  alert('Your account is inactive. Please contact your administrator for access.');
                  return;
                }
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

  // Listen for language changes from admin dashboard
  useEffect(() => {
    const handleLanguageChangeFromStorage = () => {
      const newLanguage = localStorage.getItem('appLanguage');
      if (newLanguage && newLanguage !== selectedLanguage) {
        setSelectedLanguage(newLanguage);
        // Update URL based on the new language
        if (newLanguage === "Japanese") {
          safeNavigate("/hr-bot-ja", { replace: true });
        } else {
          safeNavigate("/hr-bot-en", { replace: true });
        }
      }
    };

    window.addEventListener('languageChange', handleLanguageChangeFromStorage);
    window.addEventListener('storage', handleLanguageChangeFromStorage);

    return () => {
      window.removeEventListener('languageChange', handleLanguageChangeFromStorage);
      window.removeEventListener('storage', handleLanguageChangeFromStorage);
    };
  }, [selectedLanguage, safeNavigate]);

  // Set language based on URL - NOTE: Manual URL changes are blocked by useUrlProtection hook
  useEffect(() => {
    if (isAuthenticated) {
      // First check if we need to sync with localStorage (e.g., coming from admin dashboard)
      const storedLanguage = localStorage.getItem('appLanguage');

      // Determine which language should be active
      let targetLanguage = null;
      if (location.pathname === "/hr-bot-ja") {
        targetLanguage = "Japanese";
      } else if (location.pathname === "/hr-bot-en") {
        targetLanguage = "English";
      } else if (location.pathname === "/") {
        // Redirect to the language stored in localStorage or default Japanese
        const langToUse = storedLanguage || "Japanese";
        if (langToUse === "Japanese") {
          safeNavigate("/hr-bot-ja", { replace: true });
        } else {
          safeNavigate("/hr-bot-en", { replace: true });
        }
        return;
      }

      // If we have a target language from URL
      if (targetLanguage) {
        // If stored language differs from URL, update URL to match stored language
        if (storedLanguage && storedLanguage !== targetLanguage) {
          if (storedLanguage === "Japanese") {
            safeNavigate("/hr-bot-ja", { replace: true });
          } else {
            safeNavigate("/hr-bot-en", { replace: true });
          }
          return;
        }

        // Update state and localStorage
        setSelectedLanguage(targetLanguage);
        localStorage.setItem('appLanguage', targetLanguage);

        // Update page title
        if (targetLanguage === "Japanese") {
          document.title = 'じんじさん - HRチャットボット';
        } else {
          document.title = 'Jinji-san - HR Chatbot';
        }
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

    // Save language to localStorage and dispatch event for admin dashboard
    localStorage.setItem('appLanguage', language);
    window.dispatchEvent(new Event('languageChange'));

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

    // Set default language to Japanese on login if not already set
    if (!localStorage.getItem('appLanguage')) {
      localStorage.setItem('appLanguage', 'Japanese');
    }

    setIsAuthenticated(true);
    // Route to home page after login (default Japanese)
    safeNavigate("/hr-bot-ja");
  };

  const handleLogout = () => {
    handleLogoutInternal();
    // No need to navigate here as handleLogoutInternal redirects to OAuth2 logout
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
          <p className="mt-4 text-gray-600">{t('checkingAuth')}</p>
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