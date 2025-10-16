import React from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';

const RequireAdmin: React.FC = () => {
  const location = useLocation();

  // 🔹 Get userRole from sessionStorage
  const userRole = sessionStorage.getItem('userRole');

  // 🔹 Allow only admin or super_admin
  const isAuthorized = userRole === 'admin' || userRole === 'super_admin';

  // 🔹 If not authorized, redirect to login page
  if (!isAuthorized) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  // 🔹 If authorized, render nested routes
  return <Outlet />;
};

export default RequireAdmin;
