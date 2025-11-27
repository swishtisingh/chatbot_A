import { useEffect, useRef } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { getNavigationSafetyStatus } from '@/components/SafeNavLink';

interface UseUrlProtectionOptions {
  isAuthenticated: boolean;
  onLogout: () => void;
  enabledPaths?: string[]; // Optional: Only monitor these paths (e.g., ['/ja', '/en'] or ['/admin'])
}

// Global flag to track ONLY safe programmatic navigation
let isSafeNavigating = false;
let navigationTimeout: NodeJS.Timeout | null = null;

// Global flag to track browser back/forward navigation
let isPopStateNavigation = false;

// SessionStorage key for tracking last authorized URL (full URL including search and hash)
const AUTHORIZED_URL_KEY = 'hr_authorized_full_url';

// Global popstate listener - attach once at module load
// This ensures popstate is captured BEFORE React Router processes it
let globalPopStateAttached = false;

if (typeof window !== 'undefined' && !globalPopStateAttached) {
  globalPopStateAttached = true;

  window.addEventListener('popstate', (event) => {
    const currentPath = window.location.pathname;
    const currentFullUrl = currentPath + window.location.search + window.location.hash;

    console.log('🌍🔙 GLOBAL POPSTATE LISTENER FIRED!');
    console.log('  URL:', currentFullUrl);

    // Set global flags immediately
    isPopStateNavigation = true;
    isSafeNavigating = true;

    // Update authorized URL
    sessionStorage.setItem(AUTHORIZED_URL_KEY, currentFullUrl);

    // Clear flags after navigation completes
    if (navigationTimeout) {
      clearTimeout(navigationTimeout);
    }
    navigationTimeout = setTimeout(() => {
      isPopStateNavigation = false;
      isSafeNavigating = false;
      console.log('🌍🔓 Global popstate flags cleared');
    }, 1000);
  }, { capture: true }); // Use capture phase to fire before React Router

  console.log('🌍 Global popstate listener attached');
}

export const useUrlProtection = ({
  isAuthenticated,
  onLogout,
  enabledPaths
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

    // If enabledPaths is specified, only monitor those paths
    // BUT: If we're navigating AWAY from an enabled path, we need to handle it gracefully
    if (enabledPaths && enabledPaths.length > 0) {
      const isCurrentPathEnabled = enabledPaths.some(path => location.pathname.startsWith(path));
      const wasLastPathEnabled = authorizedUrl ? enabledPaths.some(path => authorizedUrl.startsWith(path)) : false;

      // If current path is not enabled and last path was not enabled, skip completely
      if (!isCurrentPathEnabled && !wasLastPathEnabled) {
        console.log('⏭️ Skipping: neither current nor last path in enabledPaths', location.pathname);
        return;
      }

      // If we're navigating away from an enabled path to a disabled path (e.g., /admin -> /ja)
      // Only allow if it's a safe navigation (browser back/forward or programmatic)
      if (!isCurrentPathEnabled && wasLastPathEnabled) {
        // Check if this navigation is authorized
        const isAuthorized = isSafeNavigating || getNavigationSafetyStatus() || isPopStateNavigation;

        if (isAuthorized) {
          console.log('✅ Authorized navigation away from enabled path - allowing', location.pathname);
          sessionStorage.setItem(AUTHORIZED_URL_KEY, currentFullUrl);
          return;
        } else {
          // Manual URL change detected while navigating away - trigger logout
          console.error('❌ UNAUTHORIZED navigation away from enabled path!', location.pathname);
          console.error('This hook monitors:', enabledPaths);
          console.error('Navigation flags:', {
            isSafeNavigating,
            isPopStateNavigation,
            isNavLinkSafe: getNavigationSafetyStatus()
          });

          // Trigger logout
          logoutInProgressRef.current = true;
          localStorage.clear();
          sessionStorage.clear();

          setTimeout(() => {
            onLogout();
          }, 0);

          setTimeout(() => {
            window.location.replace('/login');
          }, 50);

          return;
        }
      }
    }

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
    console.log('  isPopStateNavigation:', isPopStateNavigation);
    console.log('  isNavLinkSafe:', getNavigationSafetyStatus());

    // STRICT CHECK: If current full URL doesn't match authorized URL exactly, check if navigation is safe
    if (authorizedUrl !== currentFullUrl) {
      console.log('🔍 URL MISMATCH - Checking authorization');
      console.log('  authorizedUrl:', authorizedUrl, 'currentUrl:', currentFullUrl);
      console.log('  isSafeNavigating:', isSafeNavigating);
      console.log('  isPopStateNavigation:', isPopStateNavigation);
      console.log('  isNavLinkSafe:', getNavigationSafetyStatus());

      // Special case: Allow navigation to /login (browser back button from authenticated page)
      // This is intentional user action to go back to login page
      if (currentFullUrl === '/login') {
        console.log('✅ Navigation to /login detected - allowing and triggering logout');
        // Mark as safe to prevent the main check from blocking
        isSafeNavigating = true;
        sessionStorage.setItem(AUTHORIZED_URL_KEY, currentFullUrl);

        // Trigger logout to clear authentication
        logoutInProgressRef.current = true;
        localStorage.clear();
        sessionStorage.clear();

        setTimeout(() => {
          onLogout();
        }, 0);

        return;
      }

      // Check if navigation was done through safe methods (safeNavigate, SafeNavLink, or browser back/forward)
      const isAuthorized = isSafeNavigating || getNavigationSafetyStatus() || isPopStateNavigation;

      // Special case: Allow navigation between admin routes or between chat routes
      // ONLY if it was done through safe navigation methods (not manual URL editing)
      const isCurrentAdmin = currentFullUrl.startsWith('/admin');
      const isAuthorizedAdmin = authorizedUrl?.startsWith('/admin');
      const isCurrentChat = currentFullUrl.startsWith('/ja') || currentFullUrl.startsWith('/en');
      const isAuthorizedChat = authorizedUrl?.startsWith('/ja') || authorizedUrl?.startsWith('/en');

      // Allow transitions within the same section (admin <-> admin, chat <-> chat)
      // ONLY if authorized (via safe navigation or browser back/forward)
      if (isAuthorized && ((isCurrentAdmin && isAuthorizedAdmin) || (isCurrentChat && isAuthorizedChat))) {
        console.log('✅ Authorized navigation within same section detected - allowing');
        sessionStorage.setItem(AUTHORIZED_URL_KEY, currentFullUrl);
        return;
      }

      // Allow navigation from chat to admin or admin to chat (for authorized users)
      // ONLY if authorized (via safe navigation or browser back/forward)
      if (isAuthorized && ((isCurrentAdmin && isAuthorizedChat) || (isCurrentChat && isAuthorizedAdmin))) {
        console.log('✅ Authorized navigation between chat and admin detected - allowing');
        sessionStorage.setItem(AUTHORIZED_URL_KEY, currentFullUrl);
        return;
      }

      if (!isAuthorized) {
        // UNAUTHORIZED NAVIGATION DETECTED!
        console.error('❌❌❌ UNAUTHORIZED URL CHANGE DETECTED! ❌❌❌');
        console.error(`Expected URL: ${authorizedUrl}`);
        console.error(`Current URL: ${currentFullUrl}`);
        console.error('Navigation flags:', {
          isSafeNavigating,
          isPopStateNavigation,
          isNavLinkSafe: getNavigationSafetyStatus()
        });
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

  }, [location, location.pathname, location.search, location.hash, location.key, isAuthenticated, onLogout, enabledPaths]);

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

      console.log('🔙🔙🔙 POPSTATE EVENT FIRED! 🔙🔙🔙');
      console.log('  Current URL:', currentFullUrl);
      console.log('  EnabledPaths for this hook:', enabledPaths);
      console.log('  Event:', event);

      // ALWAYS mark popstate as safe, regardless of enabledPaths
      // This is because browser back/forward should work across all sections
      isPopStateNavigation = true;
      isSafeNavigating = true;

      // Update the authorized URL immediately
      sessionStorage.setItem(AUTHORIZED_URL_KEY, currentFullUrl);

      console.log('  ✅ MARKED AS SAFE GLOBALLY - isPopStateNavigation = true, isSafeNavigating = true');

      // Clear the flags after the navigation completes
      if (navigationTimeout) {
        clearTimeout(navigationTimeout);
      }
      navigationTimeout = setTimeout(() => {
        isPopStateNavigation = false;
        isSafeNavigating = false;
        console.log('🔓 Popstate flags cleared after timeout');
      }, 1000); // Increased timeout even more to ensure React Router completes its update
    };

    window.addEventListener('popstate', handlePopState);

    return () => {
      window.removeEventListener('popstate', handlePopState);
      if (navigationTimeout) {
        clearTimeout(navigationTimeout);
      }
    };
  }, [isAuthenticated, onLogout, location, enabledPaths]);

  return { safeNavigate };
};
