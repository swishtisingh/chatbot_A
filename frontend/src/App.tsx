import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { useState, useEffect } from "react";
import axios from "axios";
import Index from "./pages/Index";
import NotFound from "./pages/NotFound";
import { AuthProvider } from './auth/AuthContext';
import RequireAdmin from './components/RequireAdmin';
import AdminLayout from './components/AdminLayout';
import DashboardPage from './pages/admin/Dashboard';
import Users from './pages/admin/Users';
import Conversations from './pages/admin/Conversations';
import ConversationDetail from './pages/admin/ConversationDetail';
import Members from './pages/admin/Members';
import { AdminLanguageProvider } from './contexts/AdminLanguageContext';
import { apiService } from './services/apiService';

const queryClient = new QueryClient();

const App = () => {
  const [isAuthenticated, setIsAuthenticated] = useState(null); // null = checking, true/false = result
  const [isLoading, setIsLoading] = useState(true);

  // Check authentication on mount
  useEffect(() => {
    checkAuthentication();
  }, []);

  // Listen for storage changes (logout from URL protection hook)
  useEffect(() => {
    const handleStorageChange = () => {
      const isAuth = localStorage.getItem('isAuthenticated');
      // If authentication was cleared, update state immediately
      if (!isAuth && isAuthenticated) {
        console.log('App: Auth cleared via storage event, logging out');
        setIsAuthenticated(false);
      }
    };

    window.addEventListener('storage', handleStorageChange);

    // Also check periodically for localStorage changes in same tab
    const interval = setInterval(() => {
      const isAuth = localStorage.getItem('isAuthenticated');
      if (!isAuth && isAuthenticated) {
        console.log('App: Auth cleared detected, logging out');
        setIsAuthenticated(false);
      }
    }, 100);

    return () => {
      window.removeEventListener('storage', handleStorageChange);
      clearInterval(interval);
    };
  }, [isAuthenticated]);

  const checkAuthentication = async () => {

    // First check localStorage and sessionStorage
    const localAuth = localStorage.getItem('isAuthenticated');
    const sessionAuth = sessionStorage.getItem('authCompleted');

    // If we have local indicators of auth, verify with server
    if (localAuth === 'true' || sessionAuth === 'true') {
      try {
        // Verify authentication with the server
        const response = await axios.get('/oauth2/userinfo', {
          withCredentials: true,
          timeout: 5000
        });

        if (response.data && response.status === 200) {
          // console.log("User is authenticated:", response.data);

          // Ensure session storage is set
          if (!sessionStorage.getItem('authCompleted')) {
            sessionStorage.setItem('authCompleted', 'true');
          }
          if (!localStorage.getItem('isAuthenticated')) {
            localStorage.setItem('isAuthenticated', 'true');
          }
          if (!sessionStorage.getItem('userEmail') && response.data.email) {
            sessionStorage.setItem('userEmail', response.data.email);
            sessionStorage.setItem('userinfo', response.data.preferredUsername || response.data.email);
            sessionStorage.setItem('userData', JSON.stringify(response.data));
          }

          // Check if user role and active status are already set (from login flow)
          // If not set, it means this is a page refresh and we should check user status
          const existingRole = sessionStorage.getItem('userRole');
          const existingActive = sessionStorage.getItem('isUserActive');

          // Check if this is a fresh login (authCompleted was just set by LoginPage)
          // vs a page refresh (user already has auth data from a previous session)
          const isFreshLogin = sessionAuth === 'true' && localAuth === 'true' &&
                               (existingRole !== null && existingActive !== null);

          // Only call create_user if this is a page refresh and user data is missing
          // Skip if this is a fresh login (LoginPage already called create_user)
          if (!isFreshLogin && (existingRole === null || existingActive === null)) {
            try {
              const userData = response.data;
              const createUserResponse = await apiService.createUser(
                userData.user || userData.sub || '',
                userData.email || '',
                userData.preferredUsername || ''
              );

              // Check if user is inactive (from API error response)
              if (!createUserResponse.success && createUserResponse.message === 'member_inactive') {
                // Clear auth state and mark user as inactive
                sessionStorage.clear();
                sessionStorage.setItem('userMarkedInactive', 'true');
                localStorage.removeItem('isAuthenticated');
                setIsAuthenticated(false);
                setIsLoading(false);
                return;
              }

              // Store role and active status from API response
              if (createUserResponse.success && createUserResponse.data) {
                const role = createUserResponse.data.role ?? null;
                const isActive = createUserResponse.data.active ?? 1;
                sessionStorage.setItem('userRole', role === null ? '' : role);
                sessionStorage.setItem('isUserActive', String(isActive));

                // Check if user is inactive (from active field)
                if (isActive === 0) {
                  // Clear auth state and mark user as inactive
                  sessionStorage.clear();
                  sessionStorage.setItem('userMarkedInactive', 'true');
                  localStorage.removeItem('isAuthenticated');
                  setIsAuthenticated(false);
                  setIsLoading(false);
                  return;
                }
              }
            } catch (createUserError) {
              console.error("Failed to create user during auth check:", createUserError);
              // Set default values on error
              sessionStorage.setItem('userRole', '');
              sessionStorage.setItem('isUserActive', '1');
              // Continue with login even if create_user fails
            }
          }

          setIsAuthenticated(true);
          setIsLoading(false);
          return;
        }
      } catch (error) {
        console.error("Authentication verification failed:", error);
        // Clear invalid auth state
        localStorage.removeItem('isAuthenticated');
        sessionStorage.removeItem('authCompleted');
        setIsAuthenticated(false);
        setIsLoading(false);
        return;
      }
    }

    // Not authenticated
    // console.log("User is not authenticated");
    setIsAuthenticated(false);
    setIsLoading(false);
  };

  const handleLogin = () => {
    // console.log("Login successful, setting authenticated state");
    setIsAuthenticated(true);
    localStorage.setItem('isAuthenticated', 'true');
    sessionStorage.setItem('authCompleted', 'true');
  };

  const handleLogout = () => {
    console.log("App.tsx: Logging out...");

    // IMPORTANT: Clear storage FIRST, then update state
    localStorage.clear();
    sessionStorage.clear();

    // Update state to trigger re-render with isAuthenticated = false
    setIsAuthenticated(false);

    // Force immediate redirect to login page
    // Use replace to prevent back button from going to protected page
    window.location.replace('/login');
  };

  // Show loading while checking authentication
  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-gray-900 mx-auto"></div>
          <p className="mt-4 text-gray-600">Loading...</p>
        </div>
      </div>
    );
  }

  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>
        <Toaster />
        <Sonner position="top-right" />
        <BrowserRouter>
          <Routes>
            {/* Login Route */}
            <Route
              path="/login"
              element={
                isAuthenticated ? (
                  <Navigate to="/ja" replace />
                ) : (
                  <Index onLogin={handleLogin} />
                )
              }
            />

            {/* Protected Chatbot Routes */}
            <Route
              path="/ja"
              element={
                isAuthenticated ? (
                  <Index onLogout={handleLogout} isAuthenticated={isAuthenticated} />
                ) : (
                  <Navigate to="/login" replace />
                )
              }
            />

            <Route
              path="/en"
              element={
                isAuthenticated ? (
                  <Index onLogout={handleLogout} isAuthenticated={isAuthenticated} />
                ) : (
                  <Navigate to="/login" replace />
                )
              }
            />

            {/* Root Route - Default to Japanese */}
            <Route
              path="/"
              element={
                <Navigate to={isAuthenticated ? "/ja" : "/login"} replace />
              }
            />

            {/* Admin Routes - wrapped in AuthProvider */}
            <Route element={
              <AuthProvider>
                <AdminLanguageProvider>
                  <RequireAdmin />
                </AdminLanguageProvider>
              </AuthProvider>
            }>
              <Route path="/admin" element={<AdminLayout />}>
                <Route index element={<DashboardPage />} />
                <Route path="dashboard" element={<DashboardPage />} />
                <Route path="users" element={<Users />} />
                <Route path="conversations" element={<Conversations />} />
                <Route path="conversations/:chatId" element={<ConversationDetail />} />
                <Route path="members" element={<Members />} />
              </Route>
            </Route>

            {/* 404 Route */}
            <Route path="*" element={<NotFound />} />
          </Routes>
        </BrowserRouter>
      </TooltipProvider>
    </QueryClientProvider>
  );
};

export default App;