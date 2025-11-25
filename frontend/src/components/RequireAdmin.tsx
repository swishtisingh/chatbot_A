import React from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';

const RequireAdmin: React.FC = () => {
  const location = useLocation();

  // Get authentication status
  const isAuthenticated = localStorage.getItem('isAuthenticated') === 'true';
  const userRole = sessionStorage.getItem('userRole');

  console.log('RequireAdmin render - isAuthenticated:', isAuthenticated, 'userRole:', userRole, 'location:', location.pathname);

  // If not authenticated, redirect to login
  // Note: We only check authentication here, not authorization
  // AdminLayout will handle the authorization check (admin/super_admin role)
  // after fetching the user role from the API
  if (!isAuthenticated) {
    console.log('RequireAdmin - Not authenticated, redirecting to login');
    localStorage.clear();
    sessionStorage.clear();
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  // If authenticated, render nested routes
  // AdminLayout will verify authorization and show loading state while checking
  console.log('RequireAdmin - Authenticated, rendering outlet');
  return <Outlet />;
};

export default RequireAdmin;
