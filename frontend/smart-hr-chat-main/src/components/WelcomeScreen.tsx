// import hrTeamIllustration from "@/assets/hr-team-illustration.jpg";
import hrTeamIllustration from "@/assets/Onboarding-bro 1.svg";


const WelcomeScreen = () => {
  return (
    <div className="flex-1 flex flex-col items-center justify-center p-6 lg:p-8">
      <div className="max-w-2xl mx-auto text-center">
        {/* HR Team Illustration */}
        <div className="mb-8 lg:mb-12">
          <img 
            src={hrTeamIllustration} 
            alt="HR team professionals working together in a modern office"
            className="w-full max-w-md mx-auto h-auto rounded-2xl shadow-lg centerImg"
          />
        </div>

        {/* Welcome Content */}
        <div className="space-y-4 mb-20">
          <h1 className="text-3xl lg:text-4xl xl:text-5xl font-bold text-foreground leading-tight">
            Welcome to HR Connect
          </h1>
          <p className="text-lg lg:text-xl text-muted-foreground max-w-xl mx-auto leading-relaxed">
            Your personal HR assistant for leave requests, payslips, and more.
          </p>
        </div>
      </div>
    </div>
  );
};

export default WelcomeScreen;