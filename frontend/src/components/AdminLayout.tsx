import React, { useEffect, useState } from 'react';
import { Outlet, useNavigate } from 'react-router-dom';
import AdminSidebar from './AdminSidebar';
import HRBotHeader from './HRBotHeader';
import { AdminLanguageProvider, useAdminLanguage } from '../contexts/AdminLanguageContext';
import { useUrlProtection } from '@/hooks/useUrlProtection';

const AdminLayoutContent: React.FC = () => {
  const [isMobile, setIsMobile] = useState(false);
  const [isSidebarExpanded, setIsSidebarExpanded] = useState(true);
  const { selectedLanguage, setSelectedLanguage } = useAdminLanguage();
  const navigate = useNavigate();

  // Get authentication status
  const isAuthenticated = localStorage.getItem('isAuthenticated') === 'true';
  const userRole = sessionStorage.getItem('userRole');
  const isAuthorized = userRole === 'admin' || userRole === 'super_admin';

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
  const handleLogout = () => {
    // Clear all storage including auth flags
    localStorage.clear();
    sessionStorage.clear();

    // Clear all cookies to ensure Microsoft session is terminated
    clearAllCookies();

    // Redirect to OAuth2 logout to clear the OAuth session
    // This will log out from Microsoft and redirect back to login page
    window.location.href = `/oauth2/sign_out?rd=${encodeURIComponent('/login')}`;
  };

  // Protect against manual URL changes
  const { safeNavigate } = useUrlProtection({
    isAuthenticated: isAuthenticated && isAuthorized,
    onLogout: handleLogout,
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
