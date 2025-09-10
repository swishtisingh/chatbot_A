import { Menu,Plus, MessageSquare } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";


const ChatSidebar = ({ isExpanded, onToggle }) => {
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

  return (
    <aside className={`h-full bg-gray-50 border-r border-gray-200 flex-shrink-0 transition-all duration-300 ease-in-out ${
      isExpanded ? 'w-64' : 'w-20'
    }`}>
      {isExpanded ? (
        <div className="p-4 h-full flex flex-col">
          {/* Toggle Button */}
          <Button 
            variant="ghost" 
            size="icon" 
            onClick={onToggle}
            className="mb-4 hover:bg-gray-200 self-start"
          >
            <Menu className="w-5 h-5" />
          </Button>

          {/* New Chat Button */}
          <Button 
            className="w-full justify-start gap-2 mb-6 bg-blue-500 hover:bg-blue-600 text-white"
          >
            <Plus className="w-4 h-4" />
            New chat
          </Button>

          {/* Recent Chats */}
          <div className="flex-1 overflow-y-auto">
            <h3 className="text-sm font-medium text-gray-600 mb-3">Recents</h3>
            <div className="space-y-1">
              {recentChats.map((chat, index) => (
                <button
                  key={index}
                  className="w-full text-left p-3 rounded-lg text-sm text-gray-700 hover:bg-gray-200 transition-colors duration-150 flex items-center gap-2"
                >
                  <MessageSquare className="w-4 h-4 text-gray-500 flex-shrink-0" />
                  <span className="truncate">{chat}</span>
                </button>
              ))}
            </div>
          </div>

          {/* Language Buttons */}
          <div className="mt-4 pt-4 border-t border-gray-200">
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
                className="flex-1 text-xs bg-blue-500 hover:bg-blue-600 text-white"
              >
                English
              </Button>
            </div>
          </div>
        </div>
      ) : (
        <div className="h-full bg-gray-50 border-r border-gray-200 w-20 flex flex-col items-center py-4">
          {/* Toggle Button for collapsed state */}
          <Button 
            variant="ghost" 
            size="icon" 
            onClick={onToggle}
            className="mb-4 hover:bg-gray-200 w-8 h-8"
          >
            <Menu className="w-4 h-4" />
          </Button>
        </div>
      )}
    </aside>
  );
};

export default ChatSidebar;