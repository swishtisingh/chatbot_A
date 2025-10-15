import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import Index from "./pages/Index";
import NotFound from "./pages/NotFound";
import { AuthProvider } from './auth/AuthContext';
import RequireAdmin from './components/RequireAdmin';
import AdminLayout from './components/AdminLayout';
import DashboardPage from './pages/admin/Dashboard';
import Users from './pages/admin/Users';
import Conversations from './pages/admin/Conversations';
import Members from './pages/admin/Members';

const queryClient = new QueryClient();

const App = () => (
  <QueryClientProvider client={queryClient}>
    <TooltipProvider>
      <Toaster />
      <Sonner />
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Index />} />
          <Route path="/" element={<Index />} />
          <Route path="/hr-bot-ja" element={<Index />} />
          <Route path="/hr-bot-en" element={<Index />} />
          {/* Don't add catch-all here - let the second router handle admin and other paths */}
        </Routes>
      </BrowserRouter>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            {/* Chatbot routes - render null in this router since first router handles them */}
            <Route path="/" element={null} />
            <Route path="/login" element={null} />
            <Route path="/hr-bot-ja" element={null} />
            <Route path="/hr-bot-en" element={null} />

            {/* Admin routes - protected */}
            <Route element={<RequireAdmin />}>
              <Route path="/admin" element={<AdminLayout />}>
                <Route index element={<DashboardPage />} />
                <Route path="dashboard" element={<DashboardPage />} />
                <Route path="users" element={<Users />} />
                <Route path="conversations" element={<Conversations />} />
                <Route path="members" element={<Members />} />
              </Route>
            </Route>

            {/* ADD ALL CUSTOM ROUTES ABOVE THE CATCH-ALL "*" ROUTE */}
            <Route path="*" element={<NotFound />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </TooltipProvider>
  </QueryClientProvider>
);

export default App;
