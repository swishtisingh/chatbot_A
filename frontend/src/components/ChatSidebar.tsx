import React, { useState, useRef, useEffect, forwardRef, useImperativeHandle } from "react";
import { Menu, MessageSquare, MoreVertical, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import NewChat from "@/assets/NewChat.svg";
// import HRLogo from "@/assets/HR Logo.svg";
import HRLogo from "@/assets/hr_logo.svg";
import { useTranslation } from "@/utils/translations";
import MenuToggle from "@/assets/Menu.svg";
import { apiService, createNewSession } from "@/services/apiService";
import { toast } from "@/hooks/use-toast";

interface ChatSidebarProps {
  isExpanded: boolean;
  onToggle: () => void;
  selectedLanguage: string;
  onLanguageChange: (language: string) => void;
  isMobile?: boolean;
  onChatSelect?: (sessionData: any) => void;
  onChatDelete?: (sessionId: string) => void;
}

// Extend Window interface for resetWelcomeScreen
declare global {
  interface Window {
    resetWelcomeScreen?: () => void;
  }
}

const ChatSidebar = forwardRef<any, ChatSidebarProps>(({
  isExpanded,
  onToggle,
  selectedLanguage,
  onLanguageChange,
  isMobile = false,
  onChatSelect,
  onChatDelete,
}, ref) => {
  const { t } = useTranslation(selectedLanguage);
  const [recentChats, setRecentChats] = useState([]);
  const [activeDropdown, setActiveDropdown] = useState(null);
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [chatToDelete, setChatToDelete] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [selectedSessionId, setSelectedSessionId] = useState(null);
  const [showSuccessMessage, setShowSuccessMessage] = useState(false);
  const [loadingSessionId, setLoadingSessionId] = useState(null);
  const dropdownRefs = useRef({});

  // Helper function to categorize chats by date
  const categorizeChatsByDate = (chats) => {
    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const yesterday = new Date(today);
    yesterday.setDate(yesterday.getDate() - 1);
    const sevenDaysAgo = new Date(today);
    sevenDaysAgo.setDate(sevenDaysAgo.getDate() - 7);
    const thirtyDaysAgo = new Date(today);
    thirtyDaysAgo.setDate(thirtyDaysAgo.getDate() - 30);

    const categories = {
      today: [],
      yesterday: [],
      past7Days: [],
      past30Days: [],
      older: []
    };

    chats.forEach((chat) => {
      const chatDate = new Date(chat.updatedAt);
      const chatDateOnly = new Date(chatDate.getFullYear(), chatDate.getMonth(), chatDate.getDate());

      if (chatDateOnly.getTime() === today.getTime()) {
        categories.today.push(chat);
      } else if (chatDateOnly.getTime() === yesterday.getTime()) {
        categories.yesterday.push(chat);
      } else if (chatDate >= sevenDaysAgo) {
        categories.past7Days.push(chat);
      } else if (chatDate >= thirtyDaysAgo) {
        categories.past30Days.push(chat);
      } else {
        categories.older.push(chat);
      }
    });

    return categories;
  };

  // Fetch chat history function
  const fetchHistory = async (showLoading = true) => {
    if (showLoading) {
      setIsLoading(true);
    }
    try {
      const response = await apiService.getHistory();
      if (response.success && response.data) {
        // Transform history data to display format
        // Items are already sorted by most recent (updated_at) from the API
        const chats = response.data.items.map(item => ({
          sessionId: item.session_id,
          title: item.title.length > 25
            ? item.title.substring(0, 25) + "..."
            : item.title,
          fullTitle: item.title,
          updatedAt: item.updated_at,
          messageCount: item.message_count
        }));
        setRecentChats(chats);
      }
    } catch (error) {
      console.error('Error fetching chat history:', error);
    } finally {
      if (showLoading) {
        setIsLoading(false);
      }
    }
  };

  // Expose refreshHistory and setSelectedSession methods to parent
  useImperativeHandle(ref, () => ({
    refreshHistory: () => fetchHistory(false), // Don't show loading shimmer on refresh
    setSelectedSession: setSelectedSessionId
  }));

  // Fetch chat history on component mount - wait for userEmail to be available
  useEffect(() => {
    let attempts = 0;
    const maxAttempts = 30; // Max 3 seconds (30 * 100ms)
    let timeoutId = null;

    // Wait for userEmail to be set in sessionStorage before fetching history
    const checkAndFetchHistory = () => {
      const userEmail = sessionStorage.getItem('userEmail');
      attempts++;

      if (userEmail) {
        // User email is set, fetch history
        // console.log('ChatSidebar: userEmail found, fetching history with userId:', userEmail);
        fetchHistory();
      } else if (attempts < maxAttempts) {
        // Check again after a short delay
        // console.log('ChatSidebar: Waiting for userEmail to be set... (attempt', attempts, ')');
        timeoutId = setTimeout(checkAndFetchHistory, 100);
      } else {
        // Timeout reached, fetch anyway with fallback
        // console.log('ChatSidebar: Timeout reached, fetching history with fallback userId');
        fetchHistory();
      }
    };

    checkAndFetchHistory();

    // Cleanup timeout on unmount
    return () => {
      if (timeoutId) {
        clearTimeout(timeoutId);
      }
    };
  }, []);

  // Handle clicking outside to close dropdown
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (
        activeDropdown !== null &&
        dropdownRefs.current[activeDropdown] &&
        !dropdownRefs.current[activeDropdown].contains(event.target)
      ) {
        setActiveDropdown(null);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [activeDropdown]);

  const handleDeleteClick = (index) => {
    setChatToDelete(index);
    setShowDeleteModal(true);
    setActiveDropdown(null);
  };

  const confirmDelete = async () => {
    if (chatToDelete !== null) {
      const chatToDeleteData = recentChats[chatToDelete];

      try {
        // Call the delete API
        const response = await apiService.deleteSession(chatToDeleteData.sessionId);

        if (response.success) {
          // Notify parent component about deletion
          if (onChatDelete) {
            onChatDelete(chatToDeleteData.sessionId);
          }
          // Remove from the UI only if API call was successful
          setRecentChats((prevChats) =>
            prevChats.filter((_, index) => index !== chatToDelete)
          );
          // Show success message
          setShowSuccessMessage(true);
          setTimeout(() => {
            setShowSuccessMessage(false);
          }, 3000);
        } else {
          console.error('Failed to delete session:', response.message);
        }
      } catch (error) {
        console.error('Error deleting session:', error);
      }
    }
    setShowDeleteModal(false);
    setChatToDelete(null);
  };

  const cancelDelete = () => {
    setShowDeleteModal(false);
    setChatToDelete(null);
  };

  const toggleDropdown = (index) => {
    setActiveDropdown(activeDropdown === index ? null : index);
  };

  const handleChatClick = async (chat) => {
    try {
      setLoadingSessionId(chat.sessionId);
      setSelectedSessionId(chat.sessionId);

      // Notify parent that loading has started
      if (onChatSelect) {
        onChatSelect({
          sessionId: chat.sessionId,
          title: chat.fullTitle,
          messages: [],
          isLoading: true
        });
      }

      const response = await apiService.getSessionMessages(chat.sessionId);
      if (response.success && response.data) {
        // Call the parent callback with the session messages
        if (onChatSelect) {
          onChatSelect({
            sessionId: chat.sessionId,
            title: chat.fullTitle,
            messages: response.data.items,
            isLoading: false
          });
        }
      }
    } catch (error) {
      console.error('Error fetching session messages:', error);
      // Notify parent that loading failed
      if (onChatSelect) {
        onChatSelect({
          sessionId: chat.sessionId,
          title: chat.fullTitle,
          messages: [],
          isLoading: false
        });
      }
    } finally {
      setLoadingSessionId(null);
    }
  };

  return (
    <>
      <style>{`
        .sidebar-scroll::-webkit-scrollbar {
          width: 4px;
        }
        .sidebar-scroll::-webkit-scrollbar-track {
          background: transparent;
        }
        .sidebar-scroll::-webkit-scrollbar-thumb {
          background: #cbd5e1;
          border-radius: 2px;
        }
        .sidebar-scroll::-webkit-scrollbar-thumb:hover {
          background: #94a3b8;
        }
        .delete-modal-open {
          z-index: 52;
        }
        .highlightPart {
          padding: 8px 12px !important;
          border-radius: 20px !important;
        }
      `}</style>
      <aside
        className={`h-full border-r border-gray-200 flex-shrink-0 transition-all duration-300 ease-in-out ${
          isMobile ? "w-[18rem] " : (isExpanded ? "w-[18rem]" : "w-20")
        }`}
      >
        {(isExpanded || isMobile) ? (
          <div className="p-4 h-full flex flex-col bg-white">
            {/* Toggle Button and Jinji-san Name */}
            <div className="flex items-center gap-3 mb-4">
              <Button
                variant="ghost"
                size="icon"
                onClick={onToggle}
                className="hover:bg-gray-200"
              >
                {/* <Menu className="w-5 h-5" /> */}
                <img src={MenuToggle} alt="Menu" className="w-6 h-6" />
              </Button>
              <h1 className="text-l font-semibold text-[#006f88] whitespace-nowrap">{t('jinji')} </h1>
            </div>

            {/* HR Chatbot Logo */}
            <div className="flex justify-left mb-4">
              <img
                src={HRLogo}
                alt="HR Chatbot"
                className="h-[42px] cursor-pointer hover:opacity-80 transition-opacity"
                onClick={() => {
                  // Clear selected session
                  setSelectedSessionId(null);
                  // Reset the welcome screen
                  if (window.resetWelcomeScreen) {
                    window.resetWelcomeScreen();
                  }
                }}
              />
            </div>

            {/* New Chat Button */}
            <Button
              onClick={() => {
                // Clear selected session
                setSelectedSessionId(null);
                // Reset the welcome screen
                if (window.resetWelcomeScreen) {
                  window.resetWelcomeScreen();
                }
                // Session will be created when user clicks the input box
              }}
              className="w-full justify-start gap-2 mb-6 bg-[#ECECEC] text-gray-800 rounded-[20px] hover:bg-[#ECECEC] hover:text-gray-800"
            >
              <img src={NewChat} alt="New Chat" />
              {t("newChat")}
            </Button>

            {/* Recent Chats */}
            <div className="flex-1 overflow-y-auto sidebar-scroll">
              <h3 className="text-sm font-medium text-gray-600 mb-3">
                {t("recents")}
              </h3>
              <div className="space-y-1">
                {isLoading ? (
                  <div className="space-y-3">
                    {[...Array(5)].map((_, i) => (
                      <div key={i} className="flex items-center gap-2 p-3">
                        <Skeleton className="h-4 w-4 rounded" />
                        <Skeleton className="h-4 flex-1" />
                      </div>
                    ))}
                  </div>
                ) : recentChats.length === 0 ? (
                  <div className="text-center py-8 text-gray-400 text-sm">
                    <MessageSquare className="w-8 h-8 mx-auto mb-2 opacity-50" />
                    <p>No recent chats</p>
                  </div>
                ) : (
                  (() => {
                    const categorizedChats = categorizeChatsByDate(recentChats);
                    let globalIndex = 0;

                    return (
                      <>
                        {/* Today */}
                        {categorizedChats.today.length > 0 && (
                          <div className="mb-4">
                            <h4 className="text-xs font-semibold text-gray-500 mb-2 px-1">
                              {t("today") || "Today"}
                            </h4>
                            {categorizedChats.today.map((chat) => {
                              const index = globalIndex++;
                              return (
                                <div
                                  key={chat.sessionId + index}
                                  className="relative mb-1"
                                  ref={(el) => (dropdownRefs.current[index] = el)}
                                >
                                  <div
                                    className={`w-full text-left p-3 rounded-lg text-sm transition-colors duration-150 flex items-center gap-2 group cursor-pointer highlightPart ${
                                      selectedSessionId === chat.sessionId
                                        ? 'bg-[#ECECEC] text-black'
                                        : 'text-gray-700 hover:bg-gray-200'
                                    }`}
                                    onClick={() => handleChatClick(chat)}
                                  >
                                    <MessageSquare className={`w-4 h-4 flex-shrink-0 ${
                                      selectedSessionId === chat.sessionId ? 'text-gray-500' : 'text-gray-500'
                                    }`} />
                                    <span className="truncate flex-1">{chat.title}</span>
                                    <button
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        toggleDropdown(index);
                                      }}
                                      className={`opacity-0 group-hover:opacity-100 transition-opacity duration-200 p-1 ${
                                        selectedSessionId === chat.sessionId
                                          ? 'text-gray-600'
                                          : 'text-gray-500'
                                      }`}
                                    >
                                      <MoreVertical className="w-4 h-4" />
                                    </button>
                                  </div>

                                  {/* Dropdown Menu */}
                                  {activeDropdown === index && (
                                    <div className="absolute right-0 top-full mt-1 bg-white border border-gray-200 rounded-lg shadow-lg py-1 z-10 min-w-[120px]">
                                      <button
                                        onClick={() => handleDeleteClick(index)}
                                        className="w-full text-left px-3 py-2 text-sm text-red-600 hover:bg-red-50 flex items-center gap-2"
                                      >
                                        <Trash2 className="w-3 h-3" />
                                        {t("delete")}
                                      </button>
                                    </div>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        )}

                        {/* Yesterday */}
                        {categorizedChats.yesterday.length > 0 && (
                          <div className="mb-4">
                            <h4 className="text-xs font-semibold text-gray-500 mb-2 px-1">
                              {t("yesterday") || "Yesterday"}
                            </h4>
                            {categorizedChats.yesterday.map((chat) => {
                              const index = globalIndex++;
                              return (
                                <div
                                  key={chat.sessionId + index}
                                  className="relative mb-1"
                                  ref={(el) => (dropdownRefs.current[index] = el)}
                                >
                                  <div
                                    className={`w-full text-left p-3 rounded-lg text-sm transition-colors duration-150 flex items-center gap-2 group cursor-pointer highlightPart ${
                                      selectedSessionId === chat.sessionId
                                        ? 'bg-[#ECECEC] text-black'
                                        : 'text-gray-700 hover:bg-gray-200'
                                    }`}
                                    onClick={() => handleChatClick(chat)}
                                  >
                                    <MessageSquare className={`w-4 h-4 flex-shrink-0 ${
                                      selectedSessionId === chat.sessionId ? 'text-gray-500' : 'text-gray-500'
                                    }`} />
                                    <span className="truncate flex-1">{chat.title}</span>
                                    <button
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        toggleDropdown(index);
                                      }}
                                      className={`opacity-0 group-hover:opacity-100 transition-opacity duration-200 p-1 ${
                                        selectedSessionId === chat.sessionId
                                          ? 'text-gray-600'
                                          : 'text-gray-500'
                                      }`}
                                    >
                                      <MoreVertical className="w-4 h-4" />
                                    </button>
                                  </div>

                                  {/* Dropdown Menu */}
                                  {activeDropdown === index && (
                                    <div className="absolute right-0 top-full mt-1 bg-white border border-gray-200 rounded-lg shadow-lg py-1 z-10 min-w-[120px]">
                                      <button
                                        onClick={() => handleDeleteClick(index)}
                                        className="w-full text-left px-3 py-2 text-sm text-red-600 hover:bg-red-50 flex items-center gap-2"
                                      >
                                        <Trash2 className="w-3 h-3" />
                                        {t("delete")}
                                      </button>
                                    </div>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        )}

                        {/* Past 7 Days */}
                        {categorizedChats.past7Days.length > 0 && (
                          <div className="mb-4">
                            <h4 className="text-xs font-semibold text-gray-500 mb-2 px-1">
                              {t("past7Days") || "Past 7 Days"}
                            </h4>
                            {categorizedChats.past7Days.map((chat) => {
                              const index = globalIndex++;
                              return (
                                <div
                                  key={chat.sessionId + index}
                                  className="relative mb-1"
                                  ref={(el) => (dropdownRefs.current[index] = el)}
                                >
                                  <div
                                    className={`w-full text-left p-3 rounded-lg text-sm transition-colors duration-150 flex items-center gap-2 group cursor-pointer highlightPart ${
                                      selectedSessionId === chat.sessionId
                                        ? 'bg-[#ECECEC] text-black'
                                        : 'text-gray-700 hover:bg-gray-200'
                                    }`}
                                    onClick={() => handleChatClick(chat)}
                                  >
                                    <MessageSquare className={`w-4 h-4 flex-shrink-0 ${
                                      selectedSessionId === chat.sessionId ? 'text-gray-500' : 'text-gray-500'
                                    }`} />
                                    <span className="truncate flex-1">{chat.title}</span>
                                    <button
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        toggleDropdown(index);
                                      }}
                                      className={`opacity-0 group-hover:opacity-100 transition-opacity duration-200 p-1 ${
                                        selectedSessionId === chat.sessionId
                                          ? 'text-gray-600'
                                          : 'text-gray-500'
                                      }`}
                                    >
                                      <MoreVertical className="w-4 h-4" />
                                    </button>
                                  </div>

                                  {/* Dropdown Menu */}
                                  {activeDropdown === index && (
                                    <div className="absolute right-0 top-full mt-1 bg-white border border-gray-200 rounded-lg shadow-lg py-1 z-10 min-w-[120px]">
                                      <button
                                        onClick={() => handleDeleteClick(index)}
                                        className="w-full text-left px-3 py-2 text-sm text-red-600 hover:bg-red-50 flex items-center gap-2"
                                      >
                                        <Trash2 className="w-3 h-3" />
                                        {t("delete")}
                                      </button>
                                    </div>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        )}

                        {/* Past 30 Days */}
                        {categorizedChats.past30Days.length > 0 && (
                          <div className="mb-4">
                            <h4 className="text-xs font-semibold text-gray-500 mb-2 px-1">
                              {t("past30Days") || "Past 30 Days"}
                            </h4>
                            {categorizedChats.past30Days.map((chat) => {
                              const index = globalIndex++;
                              return (
                                <div
                                  key={chat.sessionId + index}
                                  className="relative mb-1"
                                  ref={(el) => (dropdownRefs.current[index] = el)}
                                >
                                  <div
                                    className={`w-full text-left p-3 rounded-lg text-sm transition-colors duration-150 flex items-center gap-2 group cursor-pointer highlightPart ${
                                      selectedSessionId === chat.sessionId
                                        ? 'bg-[#ECECEC] text-black'
                                        : 'text-gray-700 hover:bg-gray-200'
                                    }`}
                                    onClick={() => handleChatClick(chat)}
                                  >
                                    <MessageSquare className={`w-4 h-4 flex-shrink-0 ${
                                      selectedSessionId === chat.sessionId ? 'text-gray-500' : 'text-gray-500'
                                    }`} />
                                    <span className="truncate flex-1">{chat.title}</span>
                                    <button
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        toggleDropdown(index);
                                      }}
                                      className={`opacity-0 group-hover:opacity-100 transition-opacity duration-200 p-1 ${
                                        selectedSessionId === chat.sessionId
                                          ? 'text-gray-600'
                                          : 'text-gray-500'
                                      }`}
                                    >
                                      <MoreVertical className="w-4 h-4" />
                                    </button>
                                  </div>

                                  {/* Dropdown Menu */}
                                  {activeDropdown === index && (
                                    <div className="absolute right-0 top-full mt-1 bg-white border border-gray-200 rounded-lg shadow-lg py-1 z-10 min-w-[120px]">
                                      <button
                                        onClick={() => handleDeleteClick(index)}
                                        className="w-full text-left px-3 py-2 text-sm text-red-600 hover:bg-red-50 flex items-center gap-2"
                                      >
                                        <Trash2 className="w-3 h-3" />
                                        {t("delete")}
                                      </button>
                                    </div>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        )}

                        {/* Older */}
                        {categorizedChats.older.length > 0 && (
                          <div className="mb-4">
                            <h4 className="text-xs font-semibold text-gray-500 mb-2 px-1">
                              {t("older") || "Older"}
                            </h4>
                            {categorizedChats.older.map((chat) => {
                              const index = globalIndex++;
                              return (
                                <div
                                  key={chat.sessionId + index}
                                  className="relative mb-1"
                                  ref={(el) => (dropdownRefs.current[index] = el)}
                                >
                                  <div
                                    className={`w-full text-left p-3 rounded-lg text-sm transition-colors duration-150 flex items-center gap-2 group cursor-pointer highlightPart ${
                                      selectedSessionId === chat.sessionId
                                        ? 'bg-[#ECECEC] text-black'
                                        : 'text-gray-700 hover:bg-gray-200'
                                    }`}
                                    onClick={() => handleChatClick(chat)}
                                  >
                                    <MessageSquare className={`w-4 h-4 flex-shrink-0 ${
                                      selectedSessionId === chat.sessionId ? 'text-gray-500' : 'text-gray-500'
                                    }`} />
                                    <span className="truncate flex-1">{chat.title}</span>
                                    <button
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        toggleDropdown(index);
                                      }}
                                      className={`opacity-0 group-hover:opacity-100 transition-opacity duration-200 p-1 ${
                                        selectedSessionId === chat.sessionId
                                          ? 'text-gray-600'
                                          : 'text-gray-500'
                                      }`}
                                    >
                                      <MoreVertical className="w-4 h-4" />
                                    </button>
                                  </div>

                                  {/* Dropdown Menu */}
                                  {activeDropdown === index && (
                                    <div className="absolute right-0 top-full mt-1 bg-white border border-gray-200 rounded-lg shadow-lg py-1 z-10 min-w-[120px]">
                                      <button
                                        onClick={() => handleDeleteClick(index)}
                                        className="w-full text-left px-3 py-2 text-sm text-red-600 hover:bg-red-50 flex items-center gap-2"
                                      >
                                        <Trash2 className="w-3 h-3" />
                                        {t("delete")}
                                      </button>
                                    </div>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </>
                    );
                  })()
                )}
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
                  style={
                    selectedLanguage === "Japanese"
                      ? { backgroundColor: "#006F88" }
                      : {}
                  }
                >
                  {t("japanese")}
                </button>
                <button
                  onClick={() => onLanguageChange("English")}
                  className={`flex-1 py-2 px-4 text-sm font-medium rounded-full transition-all duration-200 ${
                    selectedLanguage === "English"
                      ? "text-white shadow-sm"
                      : "text-gray-600 bg-transparent hover:bg-gray-300"
                  }`}
                  style={
                    selectedLanguage === "English"
                      ? { backgroundColor: "#006F88" }
                      : {}
                  }
                >
                  {t("english")}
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
              className="mb-4 hover:bg-gray-200 w-12 h-12 rounded-[20px]"
            >
              <img src={MenuToggle} alt="Menu" className="w-6 h-6" />
            </Button>

            {/* New Chat Button for collapsed state */}
            <Button
              onClick={() => {
                // Clear selected session
                setSelectedSessionId(null);
                // Reset the welcome screen
                if (window.resetWelcomeScreen) {
                  window.resetWelcomeScreen();
                }
                // Session will be created when user clicks the input box
              }}
              size="icon"
              className="mb-6 bg-[#ECECEC] hover:bg-[#ECECEC] text-gray-800 rounded-[20px] w-12 h-12"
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
                    ...(selectedLanguage === "Japanese"
                      ? { backgroundColor: "#006F88" }
                      : {}),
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
                    ...(selectedLanguage === "English"
                      ? { backgroundColor: "#006F88" }
                      : {}),
                  }}
                >
                  EN
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Delete Confirmation Modal */}
        {showDeleteModal && (
          <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center delete-modal-open">
            <div className="bg-white rounded-lg p-6 max-w-sm mx-4 shadow-xl">
              <div className="flex items-center gap-3 mb-4">
                <div className="w-10 h-10 bg-red-100 rounded-full flex items-center justify-center">
                  <Trash2 className="w-5 h-5 text-red-600" />
                </div>
                <div>
                  <h3 className="text-lg font-semibold text-gray-900">
                    {t("deleteChat")}
                  </h3>
                </div>
              </div>
              <p className="text-gray-600 mb-6 text-sm leading-relaxed">
                {t("deleteChatConfirm")}
              </p>
              <div className="flex gap-3 justify-end">
                <Button
                  variant="outline"
                  onClick={cancelDelete}
                  className="text-gray-600 hover:bg-gray-50 border-gray-300"
                >
                  {t("cancel")}
                </Button>
                <Button
                  onClick={confirmDelete}
                  className="bg-red-600 hover:bg-red-700 text-white"
                >
                  {t("delete")}
                </Button>
              </div>
            </div>
          </div>
        )}

        {/* Success Message Toast */}
        {showSuccessMessage && (
          <div className="fixed top-4 right-4 z-[60] animate-in slide-in-from-top-5 fade-in duration-300">
            <div className="bg-green-400 rounded-lg p-4 shadow-xl border border-gray-200 min-w-[320px]">
              <div className="flex items-center gap-3">
                <div className="w-8 h-8  text-white bg-green-100 rounded-full flex items-center justify-center flex-shrink-0">
                  <svg className="w-5 h-5 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                  </svg>
                </div>
                <div className="flex-1">
                  <h3 className="text-sm font-semibold  text-white">
                    {t("chatDeleted") || "Chat Deleted"}
                  </h3>
                  <p className="text-xs  text-white mt-0.5">
                    {t("chatDeletedSuccess") || "The chat has been successfully deleted."}
                  </p>
                </div>
              </div>
            </div>
          </div>
        )}
      </aside>
    </>
  );
});

ChatSidebar.displayName = "ChatSidebar";

export default ChatSidebar;
