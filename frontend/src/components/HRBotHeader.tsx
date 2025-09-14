import { Menu, Info, Mail, User } from "lucide-react";
import { Button } from "@/components/ui/button";
// import UnionIcon from "@/assets/Union.svg";
import HRIcon from "@/assets/HR Logo.svg";

interface HRBotHeaderProps {
  onMenuClick: () => void;
}

const HRBotHeader = ({ onMenuClick }: HRBotHeaderProps) => {
  const handleEmailClick = () => {
    window.location.href = 'mailto:';
  };

  return (
    <header className="bg-white border-b border-gray-200 h-16 flex items-center justify-between px-4 sticky top-0 z-50">
      <div className="flex items-center gap-2">
        <div>
          <img 
            src={HRIcon} 
            alt="Union Logo" 
            className="w-26 h-11"
          />
        </div>
      </div>

      <div className="flex items-center gap-2">
        <Button variant="ghost" size="icon">
          <div className="w-8 h-8 rounded-full flex items-center justify-center" style={{ backgroundColor: '#C7F5FF' }}>
            <Info className="w-4 h-4 text-blue-600" />
          </div>
        </Button>
        <Button variant="ghost" size="icon" onClick={handleEmailClick}>
          <div className="w-8 h-8 rounded-full flex items-center justify-center" style={{ backgroundColor: '#C7F5FF' }}>
            <Mail className="w-4 h-4 text-blue-600" />
          </div>
        </Button>
        <Button variant="ghost" size="icon">
          <div className="w-8 h-8 rounded-full flex items-center justify-center" style={{ backgroundColor: '#C7F5FF' }}>
            <User className="w-4 h-4 text-blue-600" />
          </div>
        </Button>
      </div>
    </header>
  );
};

export default HRBotHeader;