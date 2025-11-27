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

// SessionStorage key for tracking last authorized URL (full URL including search and hash)
const AUTHORIZED_URL_KEY = 'hr_authorized_full_url';

export const useUrlProtection = ({
  isAuthenticated,
  onLogout
}: UseUrlProtectionOptions) => {
  const location = useLocation();
  const navigate = useNavigate();
  const logoutInProgressRef = useRef(false);
  const hasInitializedRef = useRef(false);

  // Get full URL string including pathname, search, and hash
  const getFullUrl = () => {
    return location.pathname + location.search + location.hash;
  };

  // Track ONLY safe programmatic navigation
  const safeNavigate = (to: string, options?: any) => {
    // console.log('🔐 safeNavigate called to:', to);
    isSafeNavigating = true;

    // Store the full authorized URL in sessionStorage
    // If 'to' doesn't include search/hash, it will be just the path
    sessionStorage.setItem(AUTHORIZED_URL_KEY, to);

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
    const currentFullUrl = getFullUrl();
    console.log('🔐 useUrlProtection effect - isAuthenticated:', isAuthenticated, 'Full URL:', currentFullUrl);

    // Skip if not authenticated or logout in progress
    if (!isAuthenticated || logoutInProgressRef.current) {
      console.log('⏭️ Skipping: not authenticated or logout in progress');
      // Clear authorized URL when not authenticated
      if (!isAuthenticated) {
        sessionStorage.removeItem(AUTHORIZED_URL_KEY);
      }
      return;
    }

    // Get the authorized full URL from sessionStorage
    const authorizedUrl = sessionStorage.getItem(AUTHORIZED_URL_KEY);

    // On first initialization, ONLY set authorized URL if it doesn't exist yet
    if (!hasInitializedRef.current) {
      hasInitializedRef.current = true;

      if (!authorizedUrl) {
        // No authorized URL exists - this is first time after login
        sessionStorage.setItem(AUTHORIZED_URL_KEY, currentFullUrl);
        console.log('🟢 Initial setup - authorized URL set to:', currentFullUrl);
        return;
      }

      // Authorized URL exists - check if current URL matches
      console.log('🟢 Component initialized - authorized URL already exists:', authorizedUrl);
    }

    console.log('🔍 URL CHECK:');
    console.log('  Authorized URL:', authorizedUrl);
    console.log('  Current URL:', currentFullUrl);
    console.log('  isSafeNavigating:', isSafeNavigating);
    console.log('  isNavLinkSafe:', getNavigationSafetyStatus());

    // STRICT CHECK: If current full URL doesn't match authorized URL exactly, check if navigation is safe
    if (authorizedUrl !== currentFullUrl) {
      console.log('🔍 URL MISMATCH - Checking authorization');
      console.log('  authorizedUrl:', authorizedUrl, 'currentUrl:', currentFullUrl);
      console.log('  isSafeNavigating:', isSafeNavigating);
      console.log('  isNavLinkSafe:', getNavigationSafetyStatus());

      // ONLY allow navigation if it was done through safeNavigate or SafeNavLink
      // Remove the exception for admin <-> chat navigation
      // ANY manual URL change should trigger logout
      const isAuthorized = isSafeNavigating || getNavigationSafetyStatus();

      if (!isAuthorized) {
        // UNAUTHORIZED NAVIGATION DETECTED!
        console.error('❌❌❌ UNAUTHORIZED URL CHANGE DETECTED! ❌❌❌');
        console.error(`Expected URL: ${authorizedUrl}`);
        console.error(`Current URL: ${currentFullUrl}`);
        console.error('User manually changed the URL! Logging out immediately!');

        // Set logout flag to prevent re-entry
        logoutInProgressRef.current = true;

        // Clear all session data FIRST
        localStorage.clear();
        sessionStorage.clear();

        // Prevent any further React rendering or navigation
        // Stop the event loop immediately
        setTimeout(() => {
          // Call logout callback (which clears storage and redirects)
          onLogout();
        }, 0);

        // Fallback: Force immediate redirect if callback doesn't work
        // Use replace to prevent back button from returning to protected page
        setTimeout(() => {
          console.error('Forcing redirect to /login');
          window.location.replace('/login');
        }, 50);

        return;
      }

      // Navigation is authorized - update the authorized URL
      console.log('✅ Authorized navigation approved - updating authorized URL to:', currentFullUrl);
      sessionStorage.setItem(AUTHORIZED_URL_KEY, currentFullUrl);
    } else {
      // console.log('✅ URL matches authorized URL - no navigation');
    }

  }, [location, location.pathname, location.search, location.hash, location.key, isAuthenticated, onLogout]);

  // Handle browser back/forward buttons
  useEffect(() => {
    if (!isAuthenticated || logoutInProgressRef.current) {
      return;
    }

    const handlePopState = (event: PopStateEvent) => {
      // IMPORTANT: Use window.location instead of React Router's location
      // because popstate fires BEFORE React Router updates its location state
      const currentPath = window.location.pathname;
      const currentFullUrl = currentPath + window.location.search + window.location.hash;
      const authorizedUrl = sessionStorage.getItem(AUTHORIZED_URL_KEY);

      console.log('🔙 Browser back/forward detected');
      console.log('  Current URL:', currentFullUrl);
      console.log('  Authorized URL:', authorizedUrl);

      // Allow back/forward navigation within allowed app sections
      // Allow navigation:
      // 1. Within /admin/* pages
      // 2. Within chat pages (/ja or /en)
      // 3. Between admin and chat sections (e.g., /admin/dashboard <-> /ja)
      const isAdminPath = currentPath.startsWith('/admin');
      const isChatPath = currentPath === '/ja' || currentPath === '/en';

      // Check if the previous URL was also in an allowed section
      const previousPath = authorizedUrl ? authorizedUrl.split('?')[0].split('#')[0] : '';
      const wasAdminPath = previousPath.startsWith('/admin');
      const wasChatPath = previousPath === '/ja' || previousPath === '/en';

      // Allow navigation if both current and previous paths are in allowed sections
      const isAllowedNavigation = (isAdminPath || isChatPath) && (wasAdminPath || wasChatPath || !authorizedUrl);

      if (isAllowedNavigation) {
        console.log('✅ Browser navigation within allowed sections - marking as safe');
        console.log('  Previous path:', previousPath);
        console.log('  Current path:', currentPath);
        // Mark this navigation as safe
        isSafeNavigating = true;
        sessionStorage.setItem(AUTHORIZED_URL_KEY, currentFullUrl);

        // Clear the safe flag after a short delay
        if (navigationTimeout) {
          clearTimeout(navigationTimeout);
        }
        navigationTimeout = setTimeout(() => {
          isSafeNavigating = false;
        }, 300);
        return;
      }

      // If navigating outside allowed sections, log out
      console.error('❌ Browser back/forward to unauthorized section - logging out');
      console.error('  Previous path:', previousPath);
      console.error('  Current path:', currentPath);
      logoutInProgressRef.current = true;
      localStorage.clear();
      sessionStorage.clear();

      // Call logout and force redirect
      setTimeout(() => {
        onLogout();
      }, 0);

      setTimeout(() => {
        window.location.replace('/login');
      }, 50);
    };

    window.addEventListener('popstate', handlePopState);

    return () => {
      window.removeEventListener('popstate', handlePopState);
      if (navigationTimeout) {
        clearTimeout(navigationTimeout);
      }
    };
  }, [isAuthenticated, onLogout, location]);

  return { safeNavigate };
};
