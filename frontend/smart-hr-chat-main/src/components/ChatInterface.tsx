import { Send } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useState } from "react";

const ChatInterface = () => {
  const [message, setMessage] = useState("");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (message.trim()) {
      console.log("Sending message:", message);
      setMessage("");
    }
  };

  return (
    <div className="absolute bottom-6 left-6 right-6 lg:left-8 lg:right-8">
      <form onSubmit={handleSubmit} className="relative">
        <Input
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          placeholder="Ask HR Bot"
          className="pr-12 h-12 bg-chat-input border-chat-border shadow-sm rounded-xl text-base placeholder:text-muted-foreground focus:ring-2 focus:ring-primary/20 focus:border-primary"
        />
        <Button
          type="submit"
          size="icon"
          className="absolute right-2 top-2 w-8 h-8 bg-primary hover:bg-primary-light text-primary-foreground rounded-lg"
          disabled={!message.trim()}
        >
          <Send className="w-4 h-4" />
        </Button>
      </form>
    </div>
  );
};

export default ChatInterface;