import React from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';

const RequireAdmin: React.FC = () => {
  const location = useLocation();

  // Get authentication status and user role
  const isAuthenticated = localStorage.getItem('isAuthenticated') === 'true';
  const userRole = sessionStorage.getItem('userRole');
  const isAuthorized = userRole === 'admin' || userRole === 'super_admin';

  // If not authenticated or not authorized, clear all data and redirect to login
  if (!isAuthenticated || !isAuthorized) {
    localStorage.clear();
    sessionStorage.clear();
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  // If authorized, render nested routes (AdminLayout will handle URL protection)
  return <Outlet />;
};

export default RequireAdmin;
