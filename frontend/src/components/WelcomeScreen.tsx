import CentralImg from "@/assets/Onboarding-bro 1.svg";
import Vector from "@/assets/Vector 1.svg";
import Background from "@/assets/Background.svg";
import ChatInterface from "./ChatInterface";
import { useState, useRef, useEffect, forwardRef, useImperativeHandle } from "react";
import { useTranslation } from "@/utils/translations";

interface WelcomeScreenProps {
  selectedLanguage: string;
  onHistoryUpdate?: () => void;
  onSessionCreated?: (sessionId: string) => void;
}

interface WelcomeScreenRef {
  loadSessionMessages: (sessionData: any) => void;
}

const WelcomeScreen = forwardRef<WelcomeScreenRef, WelcomeScreenProps>(({ selectedLanguage, onHistoryUpdate, onSessionCreated }, ref) => {

  console.log('WelcomeScreen');

  const { t } = useTranslation(selectedLanguage);
  console.log('WelcomeScreen selectedLanguage:', selectedLanguage);
  console.log('WelcomeScreen welcomeTitle translation:', t('welcomeTitle'));
  const [isExpanded, setIsExpanded] = useState(false);
  const chatInterfaceRef = useRef<any>();

  // Force re-render when language changes
  useEffect(() => {
    console.log('WelcomeScreen useEffect - language changed to:', selectedLanguage);
  }, [selectedLanguage]);

  // Expose reset function to be called from parent
  const resetChat = () => {
    setIsExpanded(false);
    if (chatInterfaceRef.current) {
      chatInterfaceRef.current.resetChat();
    }
  };

  // Expose methods to parent via ref
  useImperativeHandle(ref, () => ({
    loadSessionMessages: (sessionData) => {
      setIsExpanded(true);
      if (chatInterfaceRef.current) {
        chatInterfaceRef.current.loadSessionMessages(sessionData);
      }
    }
  }));

  // Expose the reset function globally for the sidebar to access
  window.resetWelcomeScreen = resetChat;
  
  return (
    <div 
      className="flex-1 flex flex-col items-center justify-center p-6 lg:p-8 relative"
      style={{
        backgroundImage: `url(${Background})`,
        backgroundSize: 'cover',
        backgroundPosition: 'center',
        backgroundRepeat: 'no-repeat'
      }}
    >
      {/* Conditional overlay - changes when chat starts */}
      <div 
       style={{
        backgroundImage: `url(${Background})`}}
       className={`absolute inset-0 transition-all duration-300 ${
        isExpanded 
          ? 'bg-white/90 backdrop-blur-[2px]' 
          : 'bg-white/10 backdrop-blur-[1px]'
      }`}></div>
      
      {!isExpanded && (
        <div key={selectedLanguage} className="max-w-2xl mx-auto text-center relative z-10">
          {/* HR Team Illustration */}
          <div className="mb-2 lg:mb-6">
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
          <div className="space-y-2 mb-6">
            <h1 className="text-4xl lg:text-[40px] xl:text-[40px] font-bold text-gray-900 leading-tight">
              {t('welcomeTitle')}
              {/* Enhanced Decorative Underline */}
              <div className="flex justify-end" style={{'margin-right':'72px'}}>
                   <img src={Vector} alt="Vector"></img>
              </div>
            </h1>
            <p className="text-xl lg:text-xl text-gray-600 max-w-2xl mx-auto leading-relaxed font-[400]">
              {t('welcomeSubtitle')}
            </p>
          </div>
        </div>
      )}
      
      <div 
        className={`${isExpanded ? 'mt-20' : ''}`} 
        style={{ width: '95%' }}
      >
        <ChatInterface
          ref={chatInterfaceRef}
          isExpanded={isExpanded}
          setIsExpanded={setIsExpanded}
          selectedLanguage={selectedLanguage}
          onHistoryUpdate={onHistoryUpdate}
          onSessionCreated={onSessionCreated}
        />
      </div>
    </div>
  );
});

WelcomeScreen.displayName = "WelcomeScreen";

export default WelcomeScreen;