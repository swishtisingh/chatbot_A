import { useState, useEffect, useRef } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import HRBotHeader from "./HRBotHeader";
import ChatSidebar from "./ChatSidebar";
import WelcomeScreen from "./WelcomeScreen";
import InactiveUserAlert from "./InactiveUserAlert";
import { setCurrentSessionId, apiService } from "@/services/apiService";
import { useTranslation } from "@/utils/translations";
import { useUrlProtection } from "@/hooks/useUrlProtection";

interface WelcomeScreenRef {
  loadSessionMessages: (sessionData: any) => void;
}

interface SidebarRef {
  refreshHistory: () => void;
  setSelectedSession: (sessionId: string | null) => void;
}

interface HRBotLayoutProps {
  selectedLanguage?: string;
  onLanguageChange?: (language: string) => void;
  onLogout?: () => void;
}

const HRBotLayout = ({
  selectedLanguage: propSelectedLanguage,
  onLanguageChange: propOnLanguageChange,
  onLogout: propOnLogout
}: HRBotLayoutProps) => {

  const navigate = useNavigate();
  const location = useLocation();
  const [isSidebarExpanded, setIsSidebarExpanded] = useState(true);
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);
  const [isMobile, setIsMobile] = useState(false);
  const [selectedLanguage, setSelectedLanguage] = useState(propSelectedLanguage || 'Japanese');
  const { t } = useTranslation(selectedLanguage);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const [showInactiveAlert, setShowInactiveAlert] = useState(false);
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

  // Handle logout with full cleanup
  const handleLogoutWithCleanup = () => {
    // Clear all storage including auth flags
    localStorage.clear();
    sessionStorage.clear();

    // Clear all cookies to ensure Microsoft session is terminated
    clearAllCookies();

    // Redirect to OAuth2 logout to clear the OAuth session
    window.location.href = `/oauth2/sign_out?rd=${encodeURIComponent('/login')}`;
  };

  // Get authentication status
  const isAuthenticated = localStorage.getItem('isAuthenticated') === 'true';

  // Protect against manual URL changes
  const { safeNavigate } = useUrlProtection({
    isAuthenticated: isAuthenticated,
    onLogout: handleLogoutWithCleanup,
  });

  // Reset chat_id on page load/refresh
  useEffect(() => {
    setCurrentSessionId('');
    // console.log('HRBotLayout: Reset chat_id on page load');
  }, []);

  // Sync language from props
  useEffect(() => {
    if (propSelectedLanguage) {
      setSelectedLanguage(propSelectedLanguage);
    }
  }, [propSelectedLanguage]);

  // Ensure user is (re)created once authentication completes
  useEffect(() => {
    const createUserFromSession = async () => {
      const storedUserData = sessionStorage.getItem('userData');

      if (!storedUserData) {
        console.warn('HRBotLayout: No userData in sessionStorage. Skipping createUser call.');
        return;
      }

      try {
        const userData = JSON.parse(storedUserData);
        const user = userData.user || userData.sub || '';
        const email = userData.email || '';
        const preferredUsername = userData.preferredUsername || '';

        if (!user && !email && !preferredUsername) {
          console.warn('HRBotLayout: Insufficient user data to call createUser.');
          return;
        }

        const createUserResponse = await apiService.createUser(
          user,
          email,
          preferredUsername
        );

        if (createUserResponse.success && createUserResponse.data) {
          const role = createUserResponse.data.role ?? null;
          const isActive = createUserResponse.data.active ?? 1;

          // Only update userRole if we got a valid role from API
          // Don't overwrite existing role with null/empty
          if (role !== null && role !== '') {
            sessionStorage.setItem('userRole', role);
            // console.log('HRBotLayout: User role updated:', role);
          } else {
            // Keep existing role if API returns null/empty
            // console.log('HRBotLayout: Keeping existing role, API returned:', role);
          }

          sessionStorage.setItem('isUserActive', String(isActive));
          // console.log('HRBotLayout: User active status:', isActive);

          // Dispatch custom event to notify other components
          window.dispatchEvent(new CustomEvent('userDataUpdated'));
        }
      } catch (error) {
        console.error('HRBotLayout: Failed to call createUser from useEffect:', error);
      }
    };

    createUserFromSession();
  }, []);

  // Listen for language changes from admin dashboard
  useEffect(() => {
    const handleLanguageChangeFromStorage = () => {
      const newLanguage = localStorage.getItem('appLanguage');
      if (newLanguage && newLanguage !== selectedLanguage) {
        setSelectedLanguage(newLanguage);
        // Update URL based on the new language
        if (newLanguage === "Japanese") {
          safeNavigate("/ja", { replace: true });
        } else {
          safeNavigate("/en", { replace: true });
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

  // Set language based on URL
  useEffect(() => {
    // First check if we need to sync with localStorage (e.g., coming from admin dashboard)
    const storedLanguage = localStorage.getItem('appLanguage');

    // Determine which language should be active
    let targetLanguage = null;
    if (location.pathname === "/ja") {
      targetLanguage = "Japanese";
    } else if (location.pathname === "/en") {
      targetLanguage = "English";
    } else if (location.pathname === "/") {
      // Redirect to the language stored in localStorage or default Japanese
      const langToUse = storedLanguage || "Japanese";
      if (langToUse === "Japanese") {
        safeNavigate("/ja", { replace: true });
      } else {
        safeNavigate("/en", { replace: true });
      }
      return;
    }

    // If we have a target language from URL
    if (targetLanguage) {
      // If stored language differs from URL, update URL to match stored language
      if (storedLanguage && storedLanguage !== targetLanguage) {
        if (storedLanguage === "Japanese") {
          safeNavigate("/ja", { replace: true });
        } else {
          safeNavigate("/en", { replace: true });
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
  }, [location.pathname, safeNavigate]);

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

    // Update local state
    setSelectedLanguage(language);

    // Save language to localStorage and dispatch event for admin dashboard
    localStorage.setItem('appLanguage', language);
    window.dispatchEvent(new Event('languageChange'));

    // Call parent language change handler if provided
    if (propOnLanguageChange) {
      propOnLanguageChange(language);
    }

    // Update URL based on language
    if (language === "Japanese") {
      safeNavigate("/ja");
    } else {
      safeNavigate("/en");
    }
  };

  const handleLogout = () => {
    // Clear session data
    setActiveSessionId(null);
    setCurrentSessionId('');
    
    // Clear local storage and session storage
    localStorage.removeItem('isAuthenticated');
    sessionStorage.removeItem('authCompleted');
    sessionStorage.removeItem('userinfo');
    sessionStorage.removeItem('userEmail');
    sessionStorage.removeItem('userData');
    sessionStorage.removeItem('userRole');
    sessionStorage.removeItem('isUserActive');

    // Call parent logout handler
    if (propOnLogout) {
      propOnLogout();
    } else {
      // Fallback if no parent handler provided
      navigate("/login");
    }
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

  // If on admin path, don't render the chatbot layout (AdminLayout will handle it)
  if (location.pathname.startsWith('/admin')) {
    return null;
  }

  return (
    <>
      {showInactiveAlert && (
        <InactiveUserAlert onClose={() => setShowInactiveAlert(false)} />
      )}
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
    </>
  );
};

export default HRBotLayout;
