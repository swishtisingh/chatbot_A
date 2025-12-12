import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';

const RequireSuperAdmin: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const location = useLocation();

  // Get authentication status
  const isAuthenticated = localStorage.getItem('isAuthenticated') === 'true';
  const userRole = sessionStorage.getItem('userRole');

  console.log('RequireSuperAdmin render - isAuthenticated:', isAuthenticated, 'userRole:', userRole, 'location:', location.pathname);

  // If not authenticated, redirect to login
  if (!isAuthenticated) {
    console.log('RequireSuperAdmin - Not authenticated, redirecting to login');
    localStorage.clear();
    sessionStorage.clear();
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  // Check if user is super_admin
  if (userRole !== 'super_admin') {
    console.log('RequireSuperAdmin - Not super_admin, redirecting to dashboard');
    return <Navigate to="/admin/dashboard" replace />;
  }

  // If authenticated and super_admin, render children
  console.log('RequireSuperAdmin - Authorized as super_admin, rendering children');
  return <>{children}</>;
};

export default RequireSuperAdmin;

