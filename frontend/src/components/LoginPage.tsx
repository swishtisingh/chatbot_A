import { Button } from "@/components/ui/button";
import HRIcon from "@/assets/HR Logo.svg";
import Background from "@/assets/Background.svg";

const LoginPage = ({ onLogin }) => {
  const handleMicrosoftLogin = () => {
    // Here you would integrate with Microsoft OAuth
    // For now, we'll simulate a successful login
    console.log("Initiating Microsoft login...");

    // Simulate login success
    onLogin();
  };

  return (
    <div
      className="min-h-screen flex flex-col items-center justify-center p-6"
      style={{
        backgroundImage: `url(${Background})`,
        backgroundSize: 'cover',
        backgroundPosition: 'center',
        backgroundRepeat: 'no-repeat'
      }}
    >
      {/* Optional overlay for better readability */}
      <div className="absolute inset-0 bg-white/20 backdrop-blur-[1px]"></div>

      <div className="relative z-10 w-full max-w-md">
        {/* Logo and Title */}
        <div className="text-center mb-8">
          <div className="mb-6">
            <img
              src={HRIcon}
              alt="HR Logo"
              className="w-32 h-14 mx-auto"
            />
          </div>
          <h1 className="text-3xl font-bold text-gray-900 mb-2">
            Welcome to HR Connect
          </h1>
          <p className="text-gray-600">
            Please sign in to access your HR assistant
          </p>
        </div>

        {/* Login Card */}
        <div className="bg-white/90 backdrop-blur-sm rounded-2xl shadow-xl p-8">
          <div className="space-y-6">
            {/* Microsoft Login Button */}
            <Button
              onClick={handleMicrosoftLogin}
              className="w-full h-12 bg-[#0078D4] hover:bg-[#106ebe] text-white font-medium rounded-lg transition-all duration-200 flex items-center justify-center gap-3"
            >
              {/* Microsoft Logo SVG */}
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
              <span>Login Via Microsoft Account</span>
            </Button>

            {/* Additional Info */}
            <div className="text-center">
              <p className="text-sm text-gray-500">
                Secure authentication powered by Microsoft
              </p>
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="text-center mt-8">
          <p className="text-sm text-gray-500">
            By signing in, you agree to our terms of service and privacy policy
          </p>
        </div>
      </div>
    </div>
  );
};

export default LoginPage;