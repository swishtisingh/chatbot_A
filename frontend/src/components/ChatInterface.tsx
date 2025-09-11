import { Send, Plus, MessageSquare, Menu, HelpCircle, Bell, User } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useState } from "react";

const ChatInterface = ({ isExpanded, setIsExpanded }) => {
  const [message, setMessage] = useState("");

  const handleSubmit = () => {
    if (message.trim()) {
      console.log("Sending message:", message);
      setMessage("");
    }
  };

  const handleKeyPress = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleClick = () => {
    setIsExpanded(true);
  };

  return (
    <div className={`transition-all duration-300 ease-in-out ${
      isExpanded 
        ? 'absolute left-6 right-6' 
        : 'mx-auto w-[27rem]'
    }`}>
      {/* Chat Messages Section - Only visible when expanded */}
      {isExpanded && (
        <div className="mb-6">
          {/* Assistant Message */}
          <div className="bg-white rounded-xl shadow-lg p-6 mb-4">
            <div className="flex items-start space-x-3">
              <div className="w-8 h-8 bg-blue-500 rounded-full flex items-center justify-center flex-shrink-0">
                <span className="text-white text-sm font-semibold">HR</span>
              </div>
              <div className="flex-1">
                <p className="text-gray-800 text-sm leading-relaxed">
                  Hi Priya Shukla! How may I help you? To start the search about HR queries, please type the short sentence in the search box or click on a related topic from the buttons below.
                </p>
              </div>
            </div>
          </div>
          
          {/* Quick Action Buttons - Outside the message */}
          <div className="flex flex-wrap gap-2 mb-4">
            <button className="px-3 py-2 bg-blue-50 text-blue-700 rounded-lg text-sm hover:bg-blue-100 transition-colors">
              Leave Request
            </button>
            <button className="px-3 py-2 bg-blue-50 text-blue-700 rounded-lg text-sm hover:bg-blue-100 transition-colors">
              Payslip
            </button>
            <button className="px-3 py-2 bg-blue-50 text-blue-700 rounded-lg text-sm hover:bg-blue-100 transition-colors">
              Benefits
            </button>
            <button className="px-3 py-2 bg-blue-50 text-blue-700 rounded-lg text-sm hover:bg-blue-100 transition-colors">
              Policies
            </button>
          </div>
        </div>
      )}
      
      {/* Input Section */}
      <div className="relative">
        <Input
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          onKeyPress={handleKeyPress}
          onClick={handleClick}
          placeholder="Ask HR Bot"
          className={`pr-16 bg-white border-gray-200 shadow-lg rounded-xl text-base placeholder:text-gray-500 focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all duration-300 ${
            isExpanded ? 'h-16 w-full text-lg' : 'h-10 w-full'
          }`}
        />
        <Button
          onClick={handleSubmit}
          size="icon"
          className={`absolute right-3 bg-blue-500 hover:bg-blue-600 text-white rounded-lg transition-all duration-300 ${
            isExpanded ? 'top-3 w-10 h-10' : 'top-1 w-7 h-7'
          }`}
          disabled={!message.trim()}
        >
          <Send className={`${isExpanded ? 'w-5 h-5' : 'w-3 h-3'}`} />
        </Button>
      </div>
    </div>
  );
};


export default ChatInterface;