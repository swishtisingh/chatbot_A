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

  // Check if user is already authenticated via OAuth
  useEffect(() => {
    const checkAuthentication = async () => {
      try {
        // Check if running in local development mode
        const isLocalDev = window.location.hostname === 'localhost' ||
                          window.location.hostname === '127.0.0.1' ||
                          import.meta.env.DEV;

        if (isLocalDev) {
          // Skip OAuth check in local dev
          return;
        }

        // Try to fetch user info to check if already authenticated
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
        // User not authenticated, stay on login page
        console.log("User not authenticated, showing login page");
      }
    };

    checkAuthentication();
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
      window.location.href = "/oauth2/start";
    }
  };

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