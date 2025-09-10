import CentralImg from "@/assets/Onboarding-bro 1.svg";
import Vector from "@/assets/Vector 1.svg";

const WelcomeScreen = () => {
  return (
    <div className="flex-1 flex flex-col items-center justify-center p-6 lg:p-8">
      <div className="max-w-2xl mx-auto text-center">
        {/* HR Team Illustration */}
        <div className="mb-8 lg:mb-12">
          <div className="w-full max-w-[289px] mx-auto rounded-3xl">
            <div className="flex items-center justify-center">
              <img 
                src={CentralImg} 
                alt="HR Team Collaboration" 
                className="w-full h-auto max-w-sm filter drop-shadow-sm"
                style={{ maxHeight: '280px' }}
              />
            </div>
          </div>
        </div>

        {/* Welcome Content */}
        <div className="space-y-6 mb-20">
          <h1 className="text-4xl lg:text-5xl xl:text-6xl font-bold text-gray-900 leading-tight">
            Welcome to HR Connect
            {/* Enhanced Decorative Underline */}
            <div className="flex justify-center mt-4">
                 <img src= {Vector} alt="Vector"></img>
            </div>
          </h1>
          <p className="text-xl lg:text-2xl text-gray-600 max-w-2xl mx-auto leading-relaxed font-light">
            Your personal HR assistant for leave requests, payslips, and more.
          </p>
        </div>
      </div>
    </div>
  );
};

export default WelcomeScreen;