import React from 'react';
import { NavLink, NavLinkProps, useNavigate, NavigateOptions } from 'react-router-dom';

// Global flag to mark navigation as safe
// This is accessed by useUrlProtection hook
declare global {
  interface Window {
    __markNavigationSafe: () => void;
  }
}

let isSafeNavigating = false;
let navTimeout: NodeJS.Timeout | null = null;

// Export function to check if navigation is safe
export const getNavigationSafetyStatus = () => isSafeNavigating;

// Export function to mark navigation as safe
export const markNavigationAsSafe = (targetPath?: string) => {
  // console.log('🔐 Navigation marked as SAFE', targetPath ? `to: ${targetPath}` : '');
  isSafeNavigating = true;

  // Store authorized full URL if provided (pathname + search + hash)
  if (targetPath) {
    // Update the new key that tracks full URL
    sessionStorage.setItem('hr_authorized_full_url', targetPath);
    // Also update the old key for backward compatibility
    sessionStorage.setItem('hr_authorized_path', targetPath);
    // console.log('📝 Stored authorized URL in sessionStorage:', targetPath);
  }

  if (navTimeout) {
    clearTimeout(navTimeout);
  }

  navTimeout = setTimeout(() => {
    isSafeNavigating = false;
    // console.log('🔓 Safe navigation flag cleared');
  }, 300);
};

// Hook for safe navigation in components
export const useSafeNavigate = () => {
  const navigate = useNavigate();

  return (to: string | number, options?: NavigateOptions) => {
    const targetPath = typeof to === 'string' ? to : undefined;
    markNavigationAsSafe(targetPath);
    navigate(to as string, options);
  };
};

// Make it globally available
if (typeof window !== 'undefined') {
  window.__markNavigationSafe = markNavigationAsSafe;
}

interface SafeNavLinkProps extends NavLinkProps {
  children: React.ReactNode;
}

const SafeNavLink: React.FC<SafeNavLinkProps> = ({ children, onClick, to, ...props }) => {
  const handleClick = (event: React.MouseEvent<HTMLAnchorElement>) => {
    // Mark this navigation as safe with target path
    const targetPath = typeof to === 'string' ? to : to.pathname;
    markNavigationAsSafe(targetPath);

    // Call original onClick if provided
    if (onClick) {
      onClick(event);
    }
  };

  return (
    <NavLink to={to} {...props} onClick={handleClick}>
      {children}
    </NavLink>
  );
};

export default SafeNavLink;
