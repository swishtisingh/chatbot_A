import { useEffect, useRef } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { getNavigationSafetyStatus } from '@/components/SafeNavLink';

interface UseUrlProtectionOptions {
  isAuthenticated: boolean;
  onLogout: () => void;
}

// Global flag to track ONLY safe programmatic navigation
let isSafeNavigating = false;
let navigationTimeout: NodeJS.Timeout | null = null;

// SessionStorage key for tracking last authorized path
const AUTHORIZED_PATH_KEY = 'hr_authorized_path';

export const useUrlProtection = ({
  isAuthenticated,
  onLogout
}: UseUrlProtectionOptions) => {
  const location = useLocation();
  const navigate = useNavigate();
  const logoutInProgressRef = useRef(false);
  const hasInitializedRef = useRef(false);

  // Track ONLY safe programmatic navigation
  const safeNavigate = (to: string, options?: any) => {
    // console.log('🔐 safeNavigate called to:', to);
    isSafeNavigating = true;

    // Store the authorized path in sessionStorage
    sessionStorage.setItem(AUTHORIZED_PATH_KEY, to);

    // Clear existing timeout
    if (navigationTimeout) {
      clearTimeout(navigationTimeout);
    }

    navigate(to, options);

    // Reset flag after navigation completes
    navigationTimeout = setTimeout(() => {
      isSafeNavigating = false;
      // console.log('🔓 safeNavigate flag cleared');
    }, 300);
  };

  // Main effect: Check for unauthorized URL changes on EVERY render
  useEffect(() => {
    console.log('🔐 useUrlProtection effect - isAuthenticated:', isAuthenticated, 'location:', location.pathname);

    // Skip if not authenticated or logout in progress
    if (!isAuthenticated || logoutInProgressRef.current) {
      console.log('⏭️ Skipping: not authenticated or logout in progress');
      // Clear authorized path when not authenticated
      if (!isAuthenticated) {
        sessionStorage.removeItem(AUTHORIZED_PATH_KEY);
      }
      return;
    }

    // Get the authorized path from sessionStorage
    const authorizedPath = sessionStorage.getItem(AUTHORIZED_PATH_KEY);
    const currentPath = location.pathname;

    // On first initialization, ONLY set authorized path if it doesn't exist yet
    if (!hasInitializedRef.current) {
      hasInitializedRef.current = true;

      if (!authorizedPath) {
        // No authorized path exists - this is first time after login
        sessionStorage.setItem(AUTHORIZED_PATH_KEY, currentPath);
        // console.log('🟢 Initial setup - authorized path set to:', currentPath);
        return;
      }

      // Authorized path exists - check if current path matches
      // console.log('🟢 Component initialized - authorized path already exists:', authorizedPath);
    }

    // console.log('🔍 PATH CHECK:');
    // console.log('  Authorized path:', authorizedPath);
    // console.log('  Current path:', currentPath);
    // console.log('  isSafeNavigating:', isSafeNavigating);
    // console.log('  isNavLinkSafe:', getNavigationSafetyStatus());

    // If current path doesn't match authorized path, check if navigation is safe
    if (authorizedPath !== currentPath) {
      // Check if this is navigation between authenticated areas (admin <-> chat)
      const isAdminToChat = authorizedPath?.startsWith('/admin') && (currentPath === '/ja' || currentPath === '/en');
      const isChatToAdmin = (authorizedPath === '/ja' || authorizedPath === '/en') && currentPath.startsWith('/admin');
      const isAuthenticatedNavigation = isAdminToChat || isChatToAdmin;

      console.log('🔍 PATH MISMATCH - Checking authorization');
      console.log('  authorizedPath:', authorizedPath, 'currentPath:', currentPath);
      console.log('  isAdminToChat:', isAdminToChat, 'isChatToAdmin:', isChatToAdmin);
      console.log('  isAuthenticatedNavigation:', isAuthenticatedNavigation);

      const isAuthorized = isSafeNavigating || getNavigationSafetyStatus() || isAuthenticatedNavigation;

      if (!isAuthorized) {
        // UNAUTHORIZED NAVIGATION DETECTED!
        console.error('❌❌❌ UNAUTHORIZED URL CHANGE DETECTED! ❌❌❌');
        console.error(`Expected path: ${authorizedPath}`);
        console.error(`Current path: ${currentPath}`);
        console.error('User manually changed the URL! Logging out immediately!');

        // Set logout flag
        logoutInProgressRef.current = true;

        // Clear all session data
        localStorage.clear();
        sessionStorage.clear();

        // Logout callback
        onLogout();

        // Force hard redirect to login
        window.location.href = '/login';
        return;
      }

      // Navigation is authorized - update the authorized path
      // console.log('✅ Authorized navigation approved - updating authorized path');
      sessionStorage.setItem(AUTHORIZED_PATH_KEY, currentPath);
    } else {
      // console.log('✅ Path matches authorized path - no navigation');
    }

  }, [location, location.pathname, location.key, isAuthenticated, onLogout]);

  // Block browser back/forward buttons
  useEffect(() => {
    if (!isAuthenticated || logoutInProgressRef.current) {
      return;
    }

    const handlePopState = () => {
      if (!isSafeNavigating && !getNavigationSafetyStatus()) {
        console.error('❌ Browser back/forward detected - logging out');

        logoutInProgressRef.current = true;
        localStorage.clear();
        sessionStorage.clear();
        onLogout();
        window.location.href = '/login';
      }
    };

    // Push a dummy state to prevent back button
    window.history.pushState(null, '', window.location.href);
    window.addEventListener('popstate', handlePopState);

    return () => {
      window.removeEventListener('popstate', handlePopState);
      if (navigationTimeout) {
        clearTimeout(navigationTimeout);
      }
    };
  }, [isAuthenticated, onLogout]);

  return { safeNavigate };
};
