import React from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '@/auth/AuthContext';

const RequireAdmin: React.FC = () => {
  const { user } = useAuth();
  const location = useLocation();

//   if (!user) {
//     return <Navigate to="/" state={{ from: location }} replace />;
//   }

//   if (!user.isAdmin) {
//     return <div className="p-8">You are not authorized to view this page.</div>;
//   }

  return <Outlet />;
};

export default RequireAdmin;
