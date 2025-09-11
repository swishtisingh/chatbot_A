import { Send, Plus, MessageSquare, Menu, HelpCircle, Bell, User } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useState } from "react";

const ChatInterface = () => {
  const [message, setMessage] = useState("");
  const [isExpanded, setIsExpanded] = useState(false);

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