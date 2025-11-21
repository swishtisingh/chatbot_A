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

const queryClient = new QueryClient();

const App = () => {
  const [isAuthenticated, setIsAuthenticated] = useState(null); // null = checking, true/false = result
  const [isLoading, setIsLoading] = useState(true);

  // Check authentication on mount
  useEffect(() => {
    checkAuthentication();
  }, []);

  const checkAuthentication = async () => {
    console.log("Checking authentication status...");

    // First check localStorage and sessionStorage
    const localAuth = localStorage.getItem('isAuthenticated');
    const sessionAuth = sessionStorage.getItem('authCompleted');

    console.log("LocalStorage auth:", localAuth);
    console.log("SessionStorage auth:", sessionAuth);

    // If we have local indicators of auth, verify with server
    if (localAuth === 'true' || sessionAuth === 'true') {
      try {
        // Verify authentication with the server
        const response = await axios.get('/oauth2/userinfo', {
          withCredentials: true,
          timeout: 5000
        });

        if (response.data && response.status === 200) {
          console.log("User is authenticated:", response.data);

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
    console.log("User is not authenticated");
    setIsAuthenticated(false);
    setIsLoading(false);
  };

  const handleLogin = () => {
    console.log("Login successful, setting authenticated state");
    setIsAuthenticated(true);
    localStorage.setItem('isAuthenticated', 'true');
    sessionStorage.setItem('authCompleted', 'true');
  };

  const handleLogout = () => {
    console.log("Logging out...");
    setIsAuthenticated(false);
    localStorage.removeItem('isAuthenticated');
    sessionStorage.clear();
    localStorage.removeItem('appLanguage'); // Clear language preference
    window.location.href = '/login';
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