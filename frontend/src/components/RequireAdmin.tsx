import React from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';

const RequireAdmin: React.FC = () => {
  const location = useLocation();

  // Get authentication status and user role
  const isAuthenticated = localStorage.getItem('isAuthenticated') === 'true';
  const userRole = sessionStorage.getItem('userRole');
  const isAuthorized = userRole === 'admin' || userRole === 'super_admin';

  // If not authenticated, clear all data and redirect to login
  if (!isAuthenticated) {
    localStorage.clear();
    sessionStorage.clear();
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  // If authenticated but not authorized (role not set or not admin/super_admin)
  // Redirect to chatbot without clearing storage - the role might still be loading
  if (!isAuthorized) {
    // Don't clear storage - user is authenticated, just not authorized for admin
    return <Navigate to="/ja" state={{ from: location }} replace />;
  }

  // If authorized, render nested routes (AdminLayout will handle URL protection)
  return <Outlet />;
};

export default RequireAdmin;
