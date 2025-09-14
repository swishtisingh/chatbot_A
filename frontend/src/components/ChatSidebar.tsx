import React, { useState } from "react";
import { Menu, MessageSquare } from "lucide-react";
import { Button } from "@/components/ui/button";
import NewChat from "@/assets/NewChat.svg";
import { useTranslation } from "@/utils/translations";

const ChatSidebar = ({ isExpanded, onToggle, selectedLanguage, onLanguageChange }) => {
  const { t } = useTranslation(selectedLanguage);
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
    <aside
      className={`h-full bg-gray-50 border-r border-gray-200 flex-shrink-0 transition-all duration-300 ease-in-out ${
        isExpanded ? "w-64" : "w-20"
      }`}
    >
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
            onClick={() => {
              if (window.resetWelcomeScreen) {
                window.resetWelcomeScreen();
              }
            }}
            className="w-full justify-start gap-2 mb-6 bg-[#C7F5FF] hover:bg-[#B0F0FF] text-gray-800 rounded-[20px]"
          >
            <img src={NewChat} alt="New Chat" />
            {t('newChat')}
          </Button>

          {/* Recent Chats */}
          <div className="flex-1 overflow-y-auto">
            <h3 className="text-sm font-medium text-gray-600 mb-3">{t('recents')}</h3>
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

          {/* Language Toggle Buttons */}
          <div className="mt-4 pt-4 border-t border-gray-200">
            <div className="flex bg-gray-200 rounded-full p-1">
              <button
                onClick={() => onLanguageChange("Japanese")}
                className={`flex-1 py-2 px-4 text-sm font-medium rounded-full transition-all duration-200 ${
                  selectedLanguage === "Japanese"
                    ? "text-white shadow-sm"
                    : "text-gray-600 bg-transparent hover:bg-gray-300"
                }`}
                style={selectedLanguage === "Japanese" ? { backgroundColor: "#006F88" } : {}}
              >
                {t('japanese')}
              </button>
              <button
                onClick={() => onLanguageChange("English")}
                className={`flex-1 py-2 px-4 text-sm font-medium rounded-full transition-all duration-200 ${
                  selectedLanguage === "English"
                    ? "text-white shadow-sm"
                    : "text-gray-600 bg-transparent hover:bg-gray-300"
                }`}
                style={selectedLanguage === "English" ? { backgroundColor: "#006F88" } : {}}
              >
                {t('english')}
              </button>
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

          {/* New Chat Button for collapsed state */}
          <Button 
            onClick={() => {
              if (window.resetWelcomeScreen) {
                window.resetWelcomeScreen();
              }
            }}
            size="icon"
            className="mb-6 bg-[#ECECEC] hover:bg-[#B0F0FF] text-gray-800 rounded-[20px] w-12 h-12"
          >
            <img src={NewChat} alt="New Chat" className="w-6 h-6" />
          </Button>

          {/* Language Toggle Buttons for collapsed state */}
          <div className="mt-auto mb-4">
            <div className="flex flex-col bg-gray-200 rounded-full p-1">
              <button
                onClick={() => onLanguageChange("Japanese")}
                className={`py-2 px-3 text-xs font-medium rounded-full transition-all duration-200 ${
                  selectedLanguage === "Japanese"
                    ? "text-white shadow-sm"
                    : "text-gray-600 bg-transparent hover:bg-gray-300"
                }`}
                style={{
                  lineHeight: "2rem",
                 ...(selectedLanguage === "Japanese" ? { backgroundColor: "#006F88" } : {})
                }}
              >
                JP
              </button>
              <button
                onClick={() => onLanguageChange("English")}
                className={`py-2 px-3 text-xs font-medium rounded-full transition-all duration-200 ${
                  selectedLanguage === "English"
                    ? "text-white shadow-sm"
                    : "text-gray-600 bg-transparent hover:bg-gray-300"
                }`}
                style={{
                  lineHeight: "2rem",
                  ...(selectedLanguage === "English" ? { backgroundColor: "#006F88" } : {})
                }}
              >
                EN
              </button>
            </div>
          </div>
        </div>
      )}
    </aside>
  );
};

export default ChatSidebar;