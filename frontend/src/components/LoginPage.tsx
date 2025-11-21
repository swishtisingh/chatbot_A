import React, { useEffect, useState } from 'react';
import axios from 'axios';
import Login from '@/assets/login.svg';
import { useTranslation } from '@/utils/translations';
import Background from "@/assets/Background.svg";
import { apiService } from '@/services/apiService';
import InactiveUserAlert from './InactiveUserAlert';


const LoginPage = ({ onLogin, selectedLanguage, onLanguageChange }) => {
  const { t } = useTranslation(selectedLanguage || 'English');
  const [showInactiveAlert, setShowInactiveAlert] = useState(false);

  // Set page title and clear any authorized path
  useEffect(() => {
    document.title = 'Jinji-san HR Chatbot';
    // Clear authorized path when on login page
    sessionStorage.removeItem('hr_authorized_path');
    // console.log('🔴 LoginPage mounted - cleared authorized path');
  }, []);

  // Handle OAuth callback - redirect to /oauth2/callback for oauth2-proxy to process
  useEffect(() => {
    const urlParams = new URLSearchParams(window.location.search);
    const code = urlParams.get('code');
    const state = urlParams.get('state');
    const isAuthenticated = localStorage.getItem('isAuthenticated') === 'true';
    const authCompleted = sessionStorage.getItem('authCompleted') === 'true';

    console.log("LoginPage mounted:", {
      code: code ? 'present' : 'missing',
      state: state ? 'present' : 'missing',
      isAuthenticated,
      authCompleted,
      pathname: window.location.pathname
    });

    // If we have code and state from OAuth callback, redirect to oauth2-proxy callback
    if (code && state && !authCompleted) {
      console.log("OAuth callback detected, redirecting to /oauth2/callback...");
      sessionStorage.setItem('authCompleted', 'true');
      window.location.href = `/oauth2/callback?code=${code}&state=${state}`;
      return;
    }

    // If already authenticated, fetch user info and redirect to app
    if (authCompleted && isAuthenticated) {
      console.log("Already authenticated, fetching user info...");
      fetchUserInfo();
      return;
    }

    // Skip auto-login check if user was previously marked as inactive to prevent infinite loop
    if (sessionStorage.getItem('userMarkedInactive')) {
      console.log("User was marked as inactive, skipping auto-login check");
      return;
    }

    // Otherwise, user is on login page to login (do nothing, show login button)
    console.log("User on login page, not authenticated");
  }, [onLogin]);

  // Fetch user info from oauth2-proxy after successful authentication
  const fetchUserInfo = async () => {
    try {
      const response = await axios.get('/oauth2/userinfo', {
        withCredentials: true
      });

      if (response.data) {
        // console.log("User info fetched:", response.data);

        // Store user info in sessionStorage
        if (response.data.preferredUsername) {
          sessionStorage.setItem('userinfo', response.data.preferredUsername);
          sessionStorage.setItem('userEmail', response.data.email || response.data.preferredUsername);
        }

        // Store full user data
        sessionStorage.setItem('userData', JSON.stringify(response.data));

        // Call create_user API using data from sessionStorage (independent of userinfo response)
        try {
          const storedUserData = sessionStorage.getItem('userData');
          if (storedUserData) {
            const userData = JSON.parse(storedUserData);
            const createUserResponse = await apiService.createUser(
              userData.user || userData.sub || '',
              userData.email || '',
              userData.preferredUsername || ''
            );

            // Check if user is inactive (from API error response)
            if (!createUserResponse.success && createUserResponse.message === 'member_inactive') {
              // Clear auth state but mark user as inactive to prevent auto-login loop
              sessionStorage.clear();
              sessionStorage.setItem('userMarkedInactive', 'true');
              localStorage.removeItem('isAuthenticated');
              // Show alert and prevent login
              setShowInactiveAlert(true);
              return;
            }

            // Store role and active status from API response
            if (createUserResponse.success && createUserResponse.data) {
              const role = createUserResponse.data.role ?? null;
              const isActive = createUserResponse.data.active ?? 1;
              sessionStorage.setItem('userRole', role === null ? '' : role);
              sessionStorage.setItem('isUserActive', String(isActive));
              // console.log('LoginPage: User role stored in session storage:', role);
              // console.log('LoginPage: User active status stored in session storage:', isActive);

              // Check if user is inactive (from active field)
              if (isActive === 0) {
                // Clear auth state but mark user as inactive to prevent auto-login loop
                sessionStorage.clear();
                sessionStorage.setItem('userMarkedInactive', 'true');
                localStorage.removeItem('isAuthenticated');
                // Show alert and prevent login
                setShowInactiveAlert(true);
                return;
              }
            }
          }
        } catch (createUserError) {
          console.error("Failed to create user, but continuing with login:", createUserError);
          // Set default values on error
          sessionStorage.setItem('userRole', '');
          sessionStorage.setItem('isUserActive', '1');
          // console.log('LoginPage: Error during create_user - set default role (empty) and active status (1)');
          // Continue with login even if create_user fails
        }

        // Clear inactive marker on successful login
        sessionStorage.removeItem('userMarkedInactive');

        // Mark as authenticated
        localStorage.setItem('isAuthenticated', 'true');
        sessionStorage.setItem('authCompleted', 'true');

        // Call onLogin to update parent state
        if (onLogin) {
          onLogin();
        }
      }
    } catch (error) {
      console.error("Failed to fetch user info:", error);
      // If userinfo fails, clear auth
      sessionStorage.removeItem('authCompleted');
      localStorage.removeItem('isAuthenticated');
    }
  };

  // Check if running on localhost
  const isLocalhost = window.location.hostname === 'localhost' ||
                      window.location.hostname === '127.0.0.1';

  // Direct login for localhost only
  const handleLocalLogin = async () => {
    // console.log("Local development mode - bypassing OAuth...");

    // Check if user was previously marked as inactive - if so, just show the alert
    if (sessionStorage.getItem('userMarkedInactive')) {
      setShowInactiveAlert(true);
      return;
    }

    // Clear any existing auth state before starting new login
    sessionStorage.clear();

    // Try to get user info from OAuth first (if available on localhost)
    try {
      const response = await axios.get('/oauth2/userinfo', {
        withCredentials: true
      });

      if (response.data && response.data.email) {
        // Use actual OAuth user info
        sessionStorage.setItem('userEmail', response.data.email);
        sessionStorage.setItem('userinfo', response.data.preferredUsername || response.data.email);
        sessionStorage.setItem('userData', JSON.stringify(response.data));
        // console.log("Local login with OAuth user:", response.data.email);
      } else {
        // Fallback for local dev without OAuth
        sessionStorage.setItem('userEmail', 'u-admin-000000000000000000000001');
        sessionStorage.setItem('userinfo', 'sub-admin-1');
        sessionStorage.setItem('userData', JSON.stringify({
          user: 'sub-admin-1',
          email: 'u-admin-000000000000000000000001',
          preferredUsername: 'admin1@example.com'
        }));
        // console.log("Local login with fallback user ID");
      }
    } catch (error) {
      // OAuth not available, use fallback for local dev
      sessionStorage.setItem('userEmail', 'local-dev-user-id');
      sessionStorage.setItem('userinfo', 'admin@localhost.com');
      sessionStorage.setItem('userData', JSON.stringify({
        user: 'local-dev-user',
        email: 'local-dev-user-id',
        preferredUsername: 'admin@localhost.com'
      }));
      // console.log("Local login with fallback user ID (OAuth not available)");
    }

    // Call create_user API using data from sessionStorage (independent approach)
    try {
      const storedUserData = sessionStorage.getItem('userData');
      if (storedUserData) {
        const userData = JSON.parse(storedUserData);
        const createUserResponse = await apiService.createUser(
          userData.user || userData.sub || '',
          userData.email || '',
          userData.preferredUsername || ''
        );

        // Check if user is inactive (from API error response)
        if (!createUserResponse.success && createUserResponse.message === 'member_inactive') {
          // Clear auth state but mark user as inactive to prevent auto-login loop
          sessionStorage.clear();
          sessionStorage.setItem('userMarkedInactive', 'true');
          localStorage.removeItem('isAuthenticated');
          // Show alert and prevent login
          setShowInactiveAlert(true);
          return;
        }

        // Store role and active status from API response
        if (createUserResponse.success && createUserResponse.data) {
          const role = createUserResponse.data.role ?? null;
          const isActive = createUserResponse.data.active ?? 1;
          sessionStorage.setItem('userRole', role === null ? '' : role);
          sessionStorage.setItem('isUserActive', String(isActive));
          // console.log('LoginPage (Local): User role set to:', role);
          // console.log('LoginPage (Local): User active status set to:', isActive);

          // Check if user is inactive (from active field)
          if (isActive === 0) {
            // Clear auth state but mark user as inactive to prevent auto-login loop
            sessionStorage.clear();
            sessionStorage.setItem('userMarkedInactive', 'true');
            localStorage.removeItem('isAuthenticated');
            // Show alert and prevent login
            setShowInactiveAlert(true);
            return;
          }
        }
      }
    } catch (createUserError) {
      console.error("Failed to create user, but continuing with login:", createUserError);
      // Set default values on error
      sessionStorage.setItem('userRole', '');
      sessionStorage.setItem('isUserActive', '1');
      // console.log('LoginPage (Local): Error during create_user - set default role (empty) and active status (1)');
    }

    // Clear inactive marker on successful login
    sessionStorage.removeItem('userMarkedInactive');

    localStorage.setItem('isAuthenticated', 'true');
    sessionStorage.setItem('authCompleted', 'true');

    if (onLogin) {
      onLogin();
    }
  };

  // OAuth login for dev/prod
  const handleMicrosoftLogin = () => {
    // console.log("Initiating Microsoft login...");
    // Clear any existing auth state before starting new login
    // Also clear inactive marker to allow fresh login attempt
    sessionStorage.clear();
    localStorage.removeItem('isAuthenticated');
    window.location.href = "/oauth2/start";
  };

  return (
    <>
      {showInactiveAlert && (
        <InactiveUserAlert onClose={() => setShowInactiveAlert(false)} />
      )}
      <div  style={{
              backgroundImage: `url(${Background})`}}
               className="min-h-screen bg-gradient-to-br from-blue-50 via-white to-purple-50 flex items-center justify-center p-6">
      {/* Language Toggle - Fixed position */}
      {/* <div className="fixed top-4 right-4 z-50">
        <div className="flex bg-gray-200 rounded-full p-1">
          <button
            onClick={() => onLanguageChange("Japanese")}
            className={`py-2 px-4 text-sm font-medium rounded-full transition-all duration-200 ${
              selectedLanguage === "Japanese"
                ? "text-white shadow-sm"
                : "text-gray-600 bg-transparent hover:bg-gray-300"
            }`}
            style={selectedLanguage === "Japanese" ? { backgroundColor: "#006F88" } : {}}
          >
            {t('japanese')}
          </button>
          <button
            onClick={() => onLanguageChange("English")}
            className={`py-2 px-4 text-sm font-medium rounded-full transition-all duration-200 ${
              selectedLanguage === "English"
                ? "text-white shadow-sm"
                : "text-gray-600 bg-transparent hover:bg-gray-300"
            }`}
            style={selectedLanguage === "English" ? { backgroundColor: "#006F88" } : {}}
          >
            {t('english')}
          </button>
        </div>
      </div> */}

      <div className="w-full max-w-4xl mx-auto">
        <div className="flex flex-col items-center justify-center text-center space-y-12">
          
          {/* Illustration Section */}
          <div className="w-full flex justify-center">
            <div className="relative">
              {/* Main Illustration */}
              <div className="relative z-10">
                <div>
                  <img src={Login} alt='login'/>
                </div>
              </div>
            </div>
          </div>

          {/* Content Section */}
          <div className="w-full text-center">
            {/* Main Heading */}
            <h1 className="text-4xl lg:text-[40px] font-bold text-gray-900 mb-6 leading-tight">
              {t('simplifyingWork')}
              <span className="bg-clip-text">
                {t('oneQuery')}
              </span>
            </h1>

            {/* Subtitle */}
            <p className="text-gray-600 text-lg mb-[24px] leading-relaxed">
              {t('oneStopAssistant')}
            </p>
            
            {/* Microsoft Login Button */}
            <div className="flex justify-center">
              {isLocalhost ? (
                <button
                  onClick={handleLocalLogin}
                  className="bg-gradient-to-r from-blue-600 to-blue-700 hover:from-blue-700 hover:to-blue-800 text-white font-semibold py-4 px-8 rounded-lg transition-all duration-300 flex items-center justify-center gap-3 shadow-lg hover:shadow-xl transform hover:scale-105 max-w-sm min-w-[280px]"
                  style={{height:'48px',
                    background:'#006F88'
                  }}
                >
                  {/* Microsoft Logo */}
                  <svg
                    width="20"
                    height="20"
                    viewBox="0 0 24 24"
                    fill="none"
                    className="flex-shrink-0"
                  >
                    <path d="M11.4 0H0v11.4h11.4V0z" fill="#f35325"/>
                    <path d="M24 0H12.6v11.4H24V0z" fill="#81bc06"/>
                    <path d="M11.4 12.6H0V24h11.4V12.6z" fill="#05a6f0"/>
                    <path d="M24 12.6H12.6V24H24V12.6z" fill="#ffba08"/>
                  </svg>
                  <span>{t('loginButton')}</span>
                </button>
              ) : (
                <button
                  onClick={handleMicrosoftLogin}
                  className="bg-gradient-to-r from-blue-600 to-blue-700 hover:from-blue-700 hover:to-blue-800 text-white font-semibold py-4 px-8 rounded-lg transition-all duration-300 flex items-center justify-center gap-3 shadow-lg hover:shadow-xl transform hover:scale-105 max-w-sm min-w-[280px]"
                  style={{height:'48px',
                    background:'#006F88'
                  }}
                >
                  {/* Microsoft Logo */}
                  <svg
                    width="20"
                    height="20"
                    viewBox="0 0 24 24"
                    fill="none"
                    className="flex-shrink-0"
                  >
                    <path d="M11.4 0H0v11.4h11.4V0z" fill="#f35325"/>
                    <path d="M24 0H12.6v11.4H24V0z" fill="#81bc06"/>
                    <path d="M11.4 12.6H0V24h11.4V12.6z" fill="#05a6f0"/>
                    <path d="M24 12.6H12.6V24H24V12.6z" fill="#ffba08"/>
                  </svg>
                  <span>{t('loginButton')}</span>
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
    </>
  );
};

export default LoginPage;