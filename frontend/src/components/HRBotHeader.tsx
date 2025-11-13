import { Menu, Info, Mail, User, LogOut, ChevronDown, LayoutDashboard, MessageSquare } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useState, useRef, useEffect } from "react";
import axios from "axios";
import { useSafeNavigate } from "./SafeNavLink";
import { useLocation } from "react-router-dom";
// import UnionIcon from "@/assets/Union.svg";
// import HRIcon from "@/assets/HR Logo.svg";
import HRIcon from "@/assets/fuso-logo.svg";
import pdf from "@/assets/HR_Bot_Screenshots.pdf";
import { useTranslation } from "@/utils/translations";
import { apiService } from "@/services/apiService";

interface HRBotHeaderProps {
  onMenuClick: () => void;
  onLogout?: () => void;
  selectedLanguage?: string;
  showMobileMenu?: boolean;
}

const HRBotHeader = ({ onMenuClick, onLogout, selectedLanguage, showMobileMenu }: HRBotHeaderProps) => {
  const { t } = useTranslation(selectedLanguage || 'English');
  const navigate = useSafeNavigate();
  const location = useLocation();
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [userName, setUserName] = useState('ADMIN');
  const [userEmail, setUserEmail] = useState('');
  const [userRole, setUserRole] = useState('');
  const [isAdminPage, setIsAdminPage] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  // Check if we're on admin page
  useEffect(() => {
    setIsAdminPage(location.pathname.startsWith('/admin'));
  }, [location.pathname]);

  const handleDashboardClick = () => {
    // Navigate to admin page using safe navigation
    console.log('🎯 Dashboard button clicked - navigating to /admin/dashboard');
    navigate('/admin/dashboard');
  };

  const handleChatbotClick = () => {
    // Navigate back to HR chatbot
    console.log('🎯 Chatbot button clicked - navigating to /hr-bot-en');
    navigate('/hr-bot-en');
  };

  const handleEmailClick = () => {
    window.location.href = 'mailto:';
  };

  const handleInfoClick = () => {
    // Open PDF file in new tab
    // window.open(pdf, '_blank');
  };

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

  const handleLogout = () => {
    setIsDropdownOpen(false);
    sessionStorage.clear();
    localStorage.clear();
    clearAllCookies();
    // Redirect to OAuth2 sign out or login page
    window.location.href = `/oauth2/sign_out?rd=${encodeURIComponent('/login')}`;
    if (onLogout) {
      onLogout();
    }
  };

  const toggleDropdown = () => {
    setIsDropdownOpen(!isDropdownOpen);
  };

  // Load user info from sessionStorage or fetch from API
  useEffect(() => {
    const loadUserInfo = async () => {
      // First check if user data is already in sessionStorage
      const storedUserData = sessionStorage.getItem('userData');
      const storedUserInfo = sessionStorage.getItem('userinfo');
      const storedUserRole = sessionStorage.getItem('userRole');

      // Load user role
      if (storedUserRole !== null) {
        setUserRole(storedUserRole);
        console.log("Loaded user role from session:", storedUserRole);
      }

      if (storedUserData) {
        try {
          const userData = JSON.parse(storedUserData);
          console.log("Loaded user data from session:", userData);

          if (userData.preferredUsername) {
            const nameBeforeAt = userData.preferredUsername.split('@')[0].toUpperCase();
            setUserName(nameBeforeAt);
            setUserEmail(userData.preferredUsername); // Display the actual email

            // Store user_id from 'email' field in 'userEmail' sessionStorage
            if (userData.email) {
              sessionStorage.setItem('userEmail', userData.email);
              console.log("HRBotHeader (from cached userData): Set userEmail to:", userData.email);
            }
          }
          return;
        } catch (e) {
          console.error("Error parsing stored user data:", e);
        }
      } else if (storedUserInfo) {
        // Display email from 'userinfo' key
        const nameBeforeAt = storedUserInfo.split('@')[0].toUpperCase();
        setUserName(nameBeforeAt);
        setUserEmail(storedUserInfo);
        return;
      }

      // If no stored data, try to fetch from API (for page refresh scenarios)
      if (localStorage.getItem('isAuthenticated') === 'true') {
        // Check if running on localhost
        const isLocalDev = window.location.hostname === 'localhost' ||
                          window.location.hostname === '127.0.0.1';

        // If localhost, skip userinfo API but still call create_user with local data
        if (isLocalDev) {
          console.log("HRBotHeader: Localhost detected - bypassing userinfo API, using local data");

          // Use cached data if available, otherwise set fallback
          let userData = null;
          const storedUserData = sessionStorage.getItem('userData');

          if (storedUserData) {
            console.log("HRBotHeader: Using cached userData");
            try {
              userData = JSON.parse(storedUserData);
              if (userData.preferredUsername) {
                setUserName(userData.preferredUsername.split('@')[0].toUpperCase());
                setUserEmail(userData.preferredUsername);
              }
            } catch (e) {
              console.log("Failed to parse cached userData");
              userData = null;
            }
          }

          if (!userData) {
            console.log("HRBotHeader: Setting fallback userData for local dev");
            userData = {
              user: 'local-dev-user',
              email: 'local-dev-user-id',
              preferredUsername: 'admin@localhost'
            };
            sessionStorage.setItem('userEmail', 'local-dev-user-id');
            sessionStorage.setItem('userinfo', 'admin@localhost');
            sessionStorage.setItem('userData', JSON.stringify(userData));
            setUserName('LOCAL ADMIN');
            setUserEmail('admin@localhost');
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
              console.log('HRBotHeader: User is inactive (API returned member_inactive), logging out');
              // Clear auth state and logout
              sessionStorage.clear();
              localStorage.clear();
              alert('Your account is inactive. Please contact your administrator for access.');
              if (onLogout) {
                onLogout();
              }
              return;
            }

            // Store role and active status from API response
            if (createUserResponse.success && createUserResponse.data) {
              const role = createUserResponse.data.role ?? null;
              const isActive = createUserResponse.data.active ?? 1;
              sessionStorage.setItem('userRole', role === null ? '' : role);
              sessionStorage.setItem('isUserActive', String(isActive));
              setUserRole(role === null ? '' : role);
              console.log('HRBotHeader: Local dev - User role set to:', role);
              console.log('HRBotHeader: Local dev - User active status set to:', isActive);

              // Check if user is inactive (from active field)
              if (isActive === 0) {
                console.log('HRBotHeader: User is inactive (active=0), logging out');
                // Clear auth state and logout
                sessionStorage.clear();
                localStorage.clear();
                alert('Your account is inactive. Please contact your administrator for access.');
                if (onLogout) {
                  onLogout();
                }
                return;
              }
            } else {
              // Fallback on error
              sessionStorage.setItem('userRole', '');
              sessionStorage.setItem('isUserActive', '1');
              setUserRole('');
              console.log('HRBotHeader: Local dev - User role set to empty (fallback)');
            }
          } catch (createUserError) {
            console.error("HRBotHeader: Failed to create user, but continuing:", createUserError);
            // Set default values on error
            sessionStorage.setItem('userRole', '');
            sessionStorage.setItem('isUserActive', '1');
            setUserRole('');
            console.log('HRBotHeader: Local dev - User role set to empty (error fallback)');
          }

          return;
        }

        try {
          const response = await axios.get('/oauth2/userinfo', {
            withCredentials: true
          });

          if (response.data && response.data.preferredUsername) {
            console.log("Fetched user info from API:", response.data);
            const nameBeforeAt = response.data.preferredUsername.split('@')[0].toUpperCase();
            setUserName(nameBeforeAt);
            setUserEmail(response.data.email || response.data.preferredUsername);

            // Get display email from 'preferredUsername' and user_id from 'email' field
            const displayEmail = response.data.preferredUsername;
            const userId = response.data.email; // This is actually the user_id (UUID)

            if (displayEmail) {
              const nameBeforeAt = displayEmail.split('@')[0].toUpperCase();
              setUserName(nameBeforeAt);
              setUserEmail(displayEmail);

              // Store display email in 'userinfo' and user_id in 'userEmail'
              sessionStorage.setItem('userinfo', displayEmail);
              sessionStorage.setItem('userData', JSON.stringify(response.data));
              if (userId) {
                sessionStorage.setItem('userEmail', userId);
                console.log("HRBotHeader: Set userEmail to:", userId);
              }
            }

            // Call create_user API after successfully fetching userinfo
            try {
              const createUserResponse = await apiService.createUser(
                response.data.user || response.data.sub || '',
                response.data.email || '',
                response.data.preferredUsername || ''
              );

              // Check if user is inactive (from API error response)
              if (!createUserResponse.success && createUserResponse.message === 'member_inactive') {
                console.log('HRBotHeader: User is inactive (API returned member_inactive), logging out');
                // Clear auth state and logout
                sessionStorage.clear();
                localStorage.clear();
                alert('Your account is inactive. Please contact your administrator for access.');
                if (onLogout) {
                  onLogout();
                }
                return;
              }

              // Store role and active status in session storage (even if null)
              if (createUserResponse.success && createUserResponse.data) {
                const role = createUserResponse.data.role ?? null;
                const isActive = createUserResponse.data.active ?? 1;
                sessionStorage.setItem('userRole', role === null ? '' : role);
                sessionStorage.setItem('isUserActive', String(isActive));
                setUserRole(role === null ? '' : role);
                console.log('HRBotHeader: User role stored in session storage:', role);
                console.log('HRBotHeader: User active status stored in session storage:', isActive);

                // Check if user is inactive (from active field)
                if (isActive === 0) {
                  console.log('HRBotHeader: User is inactive (active=0), logging out');
                  // Clear auth state and logout
                  sessionStorage.clear();
                  localStorage.clear();
                  alert('Your account is inactive. Please contact your administrator for access.');
                  if (onLogout) {
                    onLogout();
                  }
                  return;
                }
              }
            } catch (createUserError) {
              console.error("HRBotHeader: Failed to create user, but continuing:", createUserError);
              // Continue even if create_user fails
            }
          }
        } catch (error) {
          console.error("Failed to fetch user info:", error);
        }
      }
    };

    loadUserInfo();
  }, []);

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsDropdownOpen(false);
      }
    };

    if (isDropdownOpen) {
      document.addEventListener('mousedown', handleClickOutside);
      return () => {
        document.removeEventListener('mousedown', handleClickOutside);
      };
    }
  }, [isDropdownOpen]);

  return (
    <header className="bg-white border-b border-gray-200 h-16 flex items-center justify-between px-4 sticky top-0 z-5" style={{zIndex:'20'}}>
      <div className="flex items-center gap-2">
        {/* Mobile Menu Button - only shown on mobile */}
        {showMobileMenu && (
          <Button
            variant="ghost"
            size="icon"
            onClick={onMenuClick}
            className="hover:bg-gray-100 sm:hidden"
          >
            <Menu className="w-5 h-5" />
          </Button>
        )}
        <div>
          <img
            src={HRIcon}
            alt="Union Logo"
            className="w-26 h-6"
          />
        </div>
      </div>

      <div className="flex items-center gap-2">
        {/* Show Dashboard button when on chat page, show HR Chatbot button when on dashboard page */}
        {(userRole === 'super_admin' || userRole === 'admin') && sessionStorage.getItem('isUserActive') === '1' && (
          <>
            {!isAdminPage ? (
              // Show Dashboard button on chat page
              <Button
                variant="ghost"
                onClick={handleDashboardClick}
                className="flex items-center gap-2 px-3 py-2 bg-[#F6F6F6] hover:bg-gray-50 rounded-full transition-colors"
              >
                <LayoutDashboard className="w-4 h-4" style={{ color: '#006F88' }} />
                <span className="text-sm font-medium hidden sm:inline" style={{ color: '#006F88' }}>{t('Dashboard')} </span>
              </Button>
            ) : (
              // Show HR Chatbot button on dashboard page
              <Button
                variant="ghost"
                onClick={handleChatbotClick}
                className="flex items-center gap-2 px-3 py-2 bg-[#F6F6F6] hover:bg-gray-100 rounded-full transition-colors"
              >
                <MessageSquare className="w-4 h-4" style={{ color: '#006F88' }} />
                <span className="text-sm font-medium hidden sm:inline" style={{ color: '#006F88' }}>{t('HRChatbot')}</span>
              </Button>
            )}
          </>
        )}
        {/* <Button variant="ghost" size="icon" onClick={handleInfoClick}>
          <div className="w-8 h-8 rounded-full flex items-center justify-center" style={{ backgroundColor: '#C7F5FF' }}>
            <Info className="w-4 h-4 text-blue-600" />
          </div>
        </Button> */}
        {/* <Button variant="ghost" size="icon" onClick={handleEmailClick}>
          <div className="w-8 h-8 rounded-full flex items-center justify-center" style={{ backgroundColor: '#C7F5FF' }}>
            <Mail className="w-4 h-4 text-blue-600" />
          </div>
        </Button> */}

        {/* Profile Section with Image and Name */}
        <div className="relative profileImg" ref={dropdownRef} style={{backgroundColor: '#F6F6F6', borderRadius:'30px'}}>
          <Button 
            variant="ghost" 
            onClick={toggleDropdown}
            className="flex items-center gap-2 px-2 py-1 h-auto hover:bg-gray-50 rounded-full"
          >
            {/* Profile Picture */}
            <div className="w-8 h-8 rounded-full overflow-hidden flex items-center justify-center" style={{ backgroundColor: '#C7F5FF' }}>
              {/* Replace this src with your actual profile image path */}
              <img 
                src="/path-to-your-profile-image.jpg" 
                alt="Profile"
                className="w-full h-full object-cover"
                onError={(e) => {
                  // Fallback to User icon if image fails to load
                  e.currentTarget.style.display = 'none';
                  e.currentTarget.nextElementSibling?.classList.remove('hidden');
                }}
              />
              <User className="w-4 h-4 text-blue-600 hidden" />
            </div>
            
            {/* Profile Name */}
            <span className="text-[16px] font-medium text-gray-900 hidden sm:block">
              {userName}
            </span>

            {/* Dropdown Arrow */}
            <ChevronDown className="w-4 h-4 text-gray-500" />
          </Button>

          {/* Dropdown Menu */}
          {isDropdownOpen && (
            <div className="absolute right-0 mt-2 w-48 bg-white rounded-lg shadow-lg border border-gray-200 py-1 z-50">
              <div className="px-4 py-2 border-b border-gray-100">
                <p className="text-sm font-medium text-gray-900">{userName}</p>
                <p className="text-xs text-gray-500">{userEmail || t('adminEmail')}</p>
              </div>

              <button
                onClick={handleLogout}
                className="w-full px-4 py-2 text-left text-sm text-gray-700 hover:bg-gray-50 flex items-center gap-2 transition-colors"
              >
                <LogOut className="w-4 h-4" />
                {t('logout')}
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
};

export default HRBotHeader;