import React, { useEffect, useState } from 'react';
import { Outlet } from 'react-router-dom';
import AdminSidebar from './AdminSidebar';
import HRBotHeader from './HRBotHeader';

const AdminLayout: React.FC = () => {
  const [isMobile, setIsMobile] = useState(false);
  const [isSidebarExpanded, setIsSidebarExpanded] = useState(true);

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

  return (
    <div className="h-screen bg-white flex">
      {/* Sidebar (overlay on mobile) */}
      {isMobile && isSidebarExpanded && (
        <>
          <div className="fixed inset-0 bg-black bg-opacity-50 z-40" onClick={() => setIsSidebarExpanded(false)} />
          <AdminSidebar isExpanded={true} onToggle={() => setIsSidebarExpanded(false)} isMobile={true} />
        </>
      )}

      {!isMobile && <AdminSidebar isExpanded={isSidebarExpanded} onToggle={toggleSidebar} />}

      <div className="flex-1 flex flex-col h-full min-w-0">
        <HRBotHeader onMenuClick={toggleSidebar} onLogout={() => {}} selectedLanguage="English" showMobileMenu={isMobile} />
  <main className="flex-1 relative flex flex-col overflow-hidden bg-gray-50 p-6 safe-area-bottom">
          <Outlet />
        </main>
      </div>
    </div>
  );
};

export default AdminLayout;
