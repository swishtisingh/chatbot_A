import { Plus, MessageSquare } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface ChatSidebarProps {
  isOpen: boolean;
  onClose: () => void;
}

const recentChats = [
  "How to structure an eff...",
  "Best practices for cond...",
  "Key elements of an em...",
  "How to structure an eff...",
  "Best practices for cond...",
  "Key elements of an em...",
  "How to structure an eff...",
  "Best practices for cond...",
  "Key elements of an em...",
];

const ChatSidebar = ({ isOpen, onClose }: ChatSidebarProps) => {
  return (
    <aside className="h-full w-64 bg-sidebar-background border-r border-chat-border flex-shrink-0">
      <div className="p-4 h-full flex flex-col">
        <Button 
          className="w-full justify-start gap-2 mb-6 bg-primary hover:bg-primary-light text-primary-foreground"
        >
          <Plus className="w-4 h-4" />
          New chat
        </Button>

        <div className="flex-1 overflow-y-auto">
          <h3 className="text-sm font-medium text-muted-foreground mb-3">Recents</h3>
          <div className="space-y-1">
            {recentChats.map((chat, index) => (
              <button
                key={index}
                className="w-full text-left p-3 rounded-lg text-sm text-foreground hover:bg-sidebar-accent transition-colors duration-150 flex items-center gap-2"
              >
                <MessageSquare className="w-4 h-4 text-muted-foreground flex-shrink-0" />
                <span className="truncate">{chat}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="mt-4 pt-4 border-t border-chat-border">
          <div className="flex gap-2">
            <Button 
              variant="outline" 
              size="sm" 
              className="flex-1 text-xs"
            >
              Japanese
            </Button>
            <Button 
              size="sm" 
              className="flex-1 text-xs bg-primary hover:bg-primary-light text-primary-foreground"
            >
              English
            </Button>
          </div>
        </div>
      </div>
    </aside>
  );
};

export default ChatSidebar;