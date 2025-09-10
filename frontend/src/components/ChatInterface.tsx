import { Send, Plus, MessageSquare, Menu, HelpCircle, Bell, User } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useState } from "react";

const ChatInterface = () => {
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

  return (
    <div className="absolute bottom-2 left-6 right-6 lg:left-8 lg:right-8">
      <div className="relative">
        <Input
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          onKeyPress={handleKeyPress}
          placeholder="Ask HR Bot"
          className="pr-12 h-12 bg-white border-gray-200 shadow-sm rounded-xl text-base placeholder:text-gray-500 focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
        />
        <Button
          onClick={handleSubmit}
          size="icon"
          className="absolute right-2 top-2 w-8 h-8 bg-blue-500 hover:bg-blue-600 text-white rounded-lg"
          disabled={!message.trim()}
        >
          <Send className="w-4 h-4" />
        </Button>
      </div>
    </div>
  );
};


export default ChatInterface;