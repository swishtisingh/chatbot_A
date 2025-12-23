import { useLocation, Navigate } from "react-router-dom";

const NotFound = () => {
  const location = useLocation();

  // Log error and clear authentication immediately (before render)
  console.error("404 Error: User attempted to access non-existent route:", location.pathname);
  localStorage.removeItem('isAuthenticated');
  sessionStorage.removeItem('authCompleted');

  return <Navigate to="/login" replace />;
};

export default NotFound;
