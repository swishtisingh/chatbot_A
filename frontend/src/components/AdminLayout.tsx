import React, { useEffect, useState } from 'react';
import { Outlet, useNavigate } from 'react-router-dom';
import AdminSidebar from './AdminSidebar';
import HRBotHeader from './HRBotHeader';
import { AdminLanguageProvider, useAdminLanguage } from '../contexts/AdminLanguageContext';
import { useUrlProtection } from '@/hooks/useUrlProtection';
import { apiService } from '@/services/apiService';

const AdminLayoutContent: React.FC = () => {
  const [isMobile, setIsMobile] = useState(false);
  const [isSidebarExpanded, setIsSidebarExpanded] = useState(true);
  const [isCheckingAuth, setIsCheckingAuth] = useState(true);
  const { selectedLanguage, setSelectedLanguage } = useAdminLanguage();
  const navigate = useNavigate();

  // Get authentication status
  const isAuthenticated = localStorage.getItem('isAuthenticated') === 'true';
  const [userRole, setUserRole] = useState<string | null>(sessionStorage.getItem('userRole'));
  // Only check authorization after we've finished checking auth (API call completed)
  // This prevents premature redirects when userRole hasn't been loaded yet
  const isAuthorized = userRole === 'admin' || userRole === 'super_admin';

  console.log('AdminLayout render - isAuthenticated:', isAuthenticated, 'userRole:', userRole, 'isAuthorized:', isAuthorized, 'isCheckingAuth:', isCheckingAuth);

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

  // Call create_user API on mount to get updated role
  useEffect(() => {
    const fetchUserRole = async () => {
      try {
        const storedUserData = sessionStorage.getItem('userData');
        if (storedUserData) {
          const userData = JSON.parse(storedUserData);
          const createUserResponse = await apiService.createUser(
            userData.user || userData.sub || '',
            userData.email || '',
            userData.preferredUsername || ''
          );

          // Check if user is inactive (from API error response)
          if (!createUserResponse.success && createUserResponse.message === 'member_inactive') {
            // console.log('AdminLayout: User is inactive, logging out...');
            // Clear all storage and redirect to login
            localStorage.clear();
            sessionStorage.clear();
            sessionStorage.setItem('userMarkedInactive', 'true');
            clearAllCookies();
            window.location.href = `/oauth2/sign_out?rd=${encodeURIComponent('/login')}`;
            return;
          }

          if (createUserResponse.success && createUserResponse.data) {
            const role = createUserResponse.data.role ?? null;
            const isActive = createUserResponse.data.active ?? 1;

            // Check if user is inactive (from active field)
            if (isActive === 0) {
              // console.log('AdminLayout: User is inactive (active=0), logging out...');
              // Clear all storage and redirect to login
              localStorage.clear();
              sessionStorage.clear();
              sessionStorage.setItem('userMarkedInactive', 'true');
              clearAllCookies();
              window.location.href = `/oauth2/sign_out?rd=${encodeURIComponent('/login')}`;
              return;
            }

            // Only update userRole if we got a valid role from API
            // Don't overwrite existing role with null/empty
            if (role !== null && role !== '') {
              sessionStorage.setItem('userRole', role);
              setUserRole(role);
              // console.log('AdminLayout: User role updated to:', role);
            } else {
              // Keep existing role if API returns null/empty
              // console.log('AdminLayout: Keeping existing role, API returned:', role);
            }

            sessionStorage.setItem('isUserActive', String(isActive));
          }
        }
      } catch (error) {
        console.error('AdminLayout: Failed to fetch user role:', error);
      } finally {
        setIsCheckingAuth(false);
      }
    };

    if (isAuthenticated) {
      fetchUserRole();
    } else {
      setIsCheckingAuth(false);
    }
  }, [isAuthenticated]);

  // Handle logout
  const handleLogout = () => {
    console.log('AdminLayout: Logging out...');

    // Clear all storage including auth flags
    localStorage.clear();
    sessionStorage.clear();

    // Clear all cookies to ensure Microsoft session is terminated
    clearAllCookies();

    // Force immediate redirect to login page using replace
    // This prevents the user from going back to protected pages
    window.location.replace('/login');
  };

  // Protect against manual URL changes
  // Note: Only check isAuthenticated here, not isAuthorized
  // Authorization is checked separately in this component after API call completes
  // Only monitor admin paths (/admin/*) - don't interfere with chat routes
  const { safeNavigate } = useUrlProtection({
    isAuthenticated: isAuthenticated,
    onLogout: handleLogout,
    enabledPaths: ['/admin'], // Only monitor admin routes
  });

  useEffect(() => {
    const checkMobile = () => {
      const m = window.innerWidth < 640;
      setIsMobile(m);
      if (m) setIsSidebarExpanded(false);
    };
    checkMobile();
    window.addEventListener('resize', checkMobile);
    return () => window.removeEventListener('resize', checkMobile);
  }, []);

  const toggleSidebar = () => {
    if (isMobile) {
      setIsSidebarExpanded(!isSidebarExpanded);
    } else {
      setIsSidebarExpanded(!isSidebarExpanded);
    }
  };

  const handleLanguageChange = (language: string) => {
    setSelectedLanguage(language);
    // Dispatch event to notify chatbot about language change
    window.dispatchEvent(new Event('languageChange'));
  };

  // Update document title when language changes
  useEffect(() => {
    if (selectedLanguage === 'Japanese') {
      document.title = 'じんじさん - 管理ダッシュボード';
    } else {
      document.title = 'Jinji-san - Admin Dashboard';
    }
  }, [selectedLanguage]);

  // Show loading while checking auth
  if (isCheckingAuth) {
    return (
      <div className="h-screen flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600 mx-auto"></div>
          {/* <p className="mt-4 text-gray-600">Loading...</p> */}
        </div>
      </div>
    );
  }

  // After checking auth, if user is not authorized (not admin/super_admin), redirect to chat
  // IMPORTANT: Only check authorization AFTER API call completes (when isCheckingAuth is false)
  if (!isAuthorized) {
    // Don't clear storage here - user is authenticated but just not an admin
    // Redirect to HR chat page instead using safeNavigate
    safeNavigate('/ja', { replace: true });
    return null;
  }

  return (
    <div className="h-screen bg-white flex">
      {/* Sidebar (overlay on mobile) */}
      {isMobile && isSidebarExpanded && (
        <>
          <div className="fixed inset-0 bg-black bg-opacity-50 z-40" onClick={() => setIsSidebarExpanded(false)} />
          <AdminSidebar
            isExpanded={true}
            onToggle={() => setIsSidebarExpanded(false)}
            isMobile={true}
            selectedLanguage={selectedLanguage}
            onLanguageChange={handleLanguageChange}
          />
        </>
      )}

      {!isMobile && (
        <AdminSidebar
          isExpanded={isSidebarExpanded}
          onToggle={toggleSidebar}
          selectedLanguage={selectedLanguage}
          onLanguageChange={handleLanguageChange}
        />
      )}

      <div className="flex-1 flex flex-col h-full min-w-0">
        <HRBotHeader onMenuClick={toggleSidebar} onLogout={handleLogout} selectedLanguage={selectedLanguage} showMobileMenu={isMobile} />
  <main className="flex-1 relative flex flex-col overflow-hidden bg-gray-50 p-6 safe-area-bottom">
          <Outlet />
        </main>
      </div>
    </div>
  );
};

const AdminLayout: React.FC = () => {
  return (
    <AdminLanguageProvider>
      <AdminLayoutContent />
    </AdminLanguageProvider>
  );
};

export default AdminLayout;
