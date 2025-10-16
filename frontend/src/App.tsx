import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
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

const queryClient = new QueryClient();

const App = () => (
  <QueryClientProvider client={queryClient}>
    <TooltipProvider>
      <Toaster />
      <Sonner />
      <BrowserRouter>
        <AuthProvider>
          <Routes>
            {/* Public routes */}
            <Route path="/login" element={<Index />} />
            <Route path="/" element={<Index />} />
            <Route path="/hr-bot-ja" element={<Index />} />
            <Route path="/hr-bot-en" element={<Index />} />

            {/* Admin routes - protected */}
            <Route element={<RequireAdmin />}>
              <Route path="/admin" element={<AdminLayout />}>
                <Route index element={<DashboardPage />} />
                <Route path="dashboard" element={<DashboardPage />} />
                <Route path="users" element={<Users />} />
                <Route path="conversations" element={<Conversations />} />
                <Route path="conversations/:chatId" element={<ConversationDetail />} />
                <Route path="members" element={<Members />} />
                <Route path="*" element={<Navigate to="/login" replace />} />
              </Route>
            </Route>

            {/* Catch-all route - redirects to login */}
            <Route path="*" element={<NotFound />} />
          </Routes>
        </AuthProvider>
      </BrowserRouter>
    </TooltipProvider>
  </QueryClientProvider>
);

export default App;
