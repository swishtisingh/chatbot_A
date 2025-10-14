import React, { useEffect } from 'react';
import axios from 'axios';
import Login from '@/assets/login.svg';
import { useTranslation } from '@/utils/translations';
import Background from "@/assets/Background.svg";


const LoginPage = ({ onLogin, selectedLanguage, onLanguageChange }) => {
  const { t } = useTranslation(selectedLanguage || 'English');

  // Set page title
  useEffect(() => {
    document.title = 'Jinji-san HR Chatbot';
  }, []);

  // Check if user was redirected back from OAuth (has valid session cookie)
  useEffect(() => {
    const checkAuthenticationAfterCallback = async () => {
      try {
        // Check if running in local development mode
        const isLocalDev = window.location.hostname === 'localhost' ||
                          window.location.hostname === '127.0.0.1' ||
                          import.meta.env.DEV;

        if (isLocalDev) {
          // Skip OAuth check in local dev
          return;
        }

        // Only check if we're coming from OAuth callback or have auth flag
        const hasAuthFlag = sessionStorage.getItem('authCompleted') === 'true' ||
                           localStorage.getItem('isAuthenticated') === 'true';

        if (!hasAuthFlag) {
          // No auth flag, don't check userinfo (will get 401)
          return;
        }

        // Try to fetch user info to verify authentication
        const response = await axios.get('/oauth2/userinfo');
        if (response.data && response.data.preferredUsername) {
          // User is authenticated, store info and redirect
          console.log("User already authenticated:", response.data.preferredUsername);
          sessionStorage.setItem('userinfo', response.data.preferredUsername);
          sessionStorage.setItem('authCompleted', 'true');
          if (onLogin) {
            onLogin();
          }
        }
      } catch (error) {
        // User not authenticated or session expired, clear flags
        console.log("User not authenticated, showing login page");
        sessionStorage.removeItem('authCompleted');
        localStorage.removeItem('isAuthenticated');
      }
    };

    checkAuthenticationAfterCallback();
  }, [onLogin]);

  const handleMicrosoftLogin = () => {
    // Check if running in local development mode
    const isLocalDev = window.location.hostname === 'localhost' ||
                       window.location.hostname === '127.0.0.1' ||
                       import.meta.env.DEV;

    if (isLocalDev) {
      // For local development, bypass OAuth and go directly to app
      console.log("Local development mode - bypassing OAuth...");
      if (onLogin) {
        onLogin();
      }
    } else {
      // For production, use OAuth2 authentication
      console.log("Initiating Microsoft login...");
      // Set a flag that we're starting OAuth process
      sessionStorage.setItem('oauthInProgress', 'true');
      window.location.href = "/oauth2/start";
    }
  };

  // Check if we just returned from OAuth callback
  useEffect(() => {
    const handleOAuthCallback = async () => {
      const isLocalDev = window.location.hostname === 'localhost' ||
                        window.location.hostname === '127.0.0.1' ||
                        import.meta.env.DEV;

      if (isLocalDev) return;

      // Check if OAuth was in progress OR if we have code/state params (OAuth callback)
      const urlParams = new URLSearchParams(window.location.search);
      const hasOAuthParams = urlParams.has('code') || urlParams.has('state');
      const oauthInProgress = sessionStorage.getItem('oauthInProgress');

      if (oauthInProgress === 'true' || hasOAuthParams) {
        console.log("Returned from OAuth, checking authentication...");
        sessionStorage.removeItem('oauthInProgress');

        // Wait a bit for oauth2-proxy to set the cookie
        await new Promise(resolve => setTimeout(resolve, 500));

        // Retry logic with exponential backoff
        const maxRetries = 3;
        let retryCount = 0;
        let success = false;

        while (retryCount < maxRetries && !success) {
          try {
            console.log(`Attempting to fetch user info (attempt ${retryCount + 1}/${maxRetries})...`);

            // Try to fetch user info with credentials
            const response = await axios.get('/oauth2/userinfo', {
              withCredentials: true,
              headers: {
                'Accept': 'application/json',
              }
            });

            if (response.data && response.data.preferredUsername) {
              console.log("OAuth successful:", response.data.preferredUsername);
              sessionStorage.setItem('userinfo', response.data.preferredUsername);
              sessionStorage.setItem('authCompleted', 'true');
              localStorage.setItem('isAuthenticated', 'true');

              // Redirect to app
              if (onLogin) {
                onLogin();
              }
              success = true;
            }
          } catch (error) {
            retryCount++;
            if (retryCount < maxRetries) {
              console.log(`Failed, retrying in ${retryCount * 500}ms...`);
              await new Promise(resolve => setTimeout(resolve, retryCount * 500));
            } else {
              console.error("Failed to authenticate after OAuth after all retries:", error);
              // Maybe OAuth callback didn't complete properly
              // Redirect to OAuth start again
              console.log("Redirecting to OAuth again...");
              window.location.href = "/oauth2/start";
            }
          }
        }
      }
    };

    handleOAuthCallback();
  }, [onLogin]);

  return (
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
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default LoginPage;