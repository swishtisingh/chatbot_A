import React from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';

const RequireAdmin: React.FC = () => {
  const location = useLocation();

  // Get authentication status
  const isAuthenticated = localStorage.getItem('isAuthenticated') === 'true';

  // If not authenticated, redirect to login
  // Note: We only check authentication here, not authorization
  // AdminLayout will handle the authorization check (admin/super_admin role)
  // after fetching the user role from the API
  if (!isAuthenticated) {
    localStorage.clear();
    sessionStorage.clear();
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  // If authenticated, render nested routes
  // AdminLayout will verify authorization and show loading state while checking
  return <Outlet />;
};

export default RequireAdmin;
