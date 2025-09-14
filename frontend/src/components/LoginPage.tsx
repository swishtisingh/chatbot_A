import React from 'react';
import Login from '@/assets/login.svg';

const LoginPage = ({ onLogin }) => {
  const handleMicrosoftLogin = () => {
    // Here you would integrate with Microsoft OAuth
    // For now, we'll simulate a successful login
    console.log("Initiating Microsoft login...");
    
    // Simulate login success
    if (onLogin) {
      onLogin();
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 via-white to-purple-50 flex items-center justify-center p-6">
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
              Simplifying Work,
              <span className="bg-clip-text">
                One Query at a Time
              </span>
            </h1>
            
            {/* Subtitle */}
            <p className="text-gray-600 text-lg mb-[24px] leading-relaxed">
              Your one-stop assistant for all HR queries – salary, leave, benefits, and more.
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
                <span>Login via Microsoft Account</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default LoginPage;