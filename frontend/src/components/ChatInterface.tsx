import {
  Send,
  Plus,
  MessageSquare,
  Menu,
  HelpCircle,
  Bell,
  User,
  ThumbsUp,
  ThumbsDown,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  useState,
  useEffect,
  useImperativeHandle,
  forwardRef,
  useRef,
} from "react";
import SendButton from "@/assets/Send Button.svg";
import { apiService } from "@/services/apiService";

const ChatInterface = forwardRef(({ isExpanded, setIsExpanded }, ref) => {
  const [message, setMessage] = useState("");
  const [chatMessages, setChatMessages] = useState([]);
  const [selectedButton, setSelectedButton] = useState(null);
  const [categories, setCategories] = useState([]);
  const [welcomeMessage, setWelcomeMessage] = useState("");
  const chatContainerRef = useRef(null);

  // Auto-scroll to bottom when new messages are added
  useEffect(() => {
    if (chatContainerRef.current) {
      chatContainerRef.current.scrollTop =
        chatContainerRef.current.scrollHeight;
    }
  }, [chatMessages]);

  // Expose reset function to parent components
  useImperativeHandle(ref, () => ({
    resetChat: () => {
      setChatMessages([]);
      setMessage("");
      setSelectedButton(null);
      setCategories([]);
      setWelcomeMessage("");
    },
  }));

  const handleSubmit = () => {
    if (message.trim()) {
      // Add user message
      const userMessage = {
        type: "user",
        content: message.trim(),
        timestamp: Date.now(),
      };
      setChatMessages((prev) => [...prev, userMessage]);

      // Simulate assistant response
      setTimeout(() => {
        const assistantResponse = {
          type: "assistant",
          content: `Thank you for your query about "${message.trim()}". I'm here to help you with that. Let me provide you with the relevant information.`,
          timestamp: Date.now(),
        };
        setChatMessages((prev) => [...prev, assistantResponse]);
      }, 1000);

      setMessage("");
    }
  };

  const handleButtonClick = (buttonText) => {
    // Set selected button for highlighting
    setSelectedButton(buttonText);

    // Add user message from button click
    const userMessage = {
      type: "user",
      content: buttonText,
      timestamp: Date.now(),
    };
    setChatMessages((prev) => [...prev, userMessage]);

    // Generate appropriate assistant response based on button
    setTimeout(() => {
      let assistantResponse = "";
      switch (buttonText) {
        case "Time/Absence":
          assistantResponse =
            "I can help you with time and absence requests including vacation days, sick leave, personal time off, and attendance tracking. What specific information do you need?";
          break;
        case "Personal Data Management":
          assistantResponse =
            "I can assist you with personal data management including updating your contact information, emergency contacts, banking details, and other personal records. How can I help?";
          break;
        case "Compensations/ Benefits":
          assistantResponse =
            "I can provide information about your compensation and benefits including salary details, health insurance, retirement plans, wellness programs, and other employee benefits. Which aspect would you like to know more about?";
          break;
        case "Evaluation/ Development":
          assistantResponse =
            "I can help you with performance evaluations, career development opportunities, training programs, and professional growth planning. What would you like to explore?";
          break;
        case "Business Trip":
          assistantResponse =
            "I can assist you with business trip planning, travel policies, expense reporting, and travel arrangements. What do you need help with regarding business travel?";
          break;
        // Legacy support for old buttons (in case they're still used somewhere)
        case "Leave Request":
          assistantResponse =
            "I can help you with leave requests. You can apply for different types of leave including annual leave, sick leave, and personal leave. Would you like me to guide you through the application process?";
          break;
        case "Payslip":
          assistantResponse =
            "For payslip inquiries, I can help you access your current and previous payslips, understand deductions, and explain your salary components. What specific information do you need?";
          break;
        case "Benefits":
          assistantResponse =
            "I can provide information about your employee benefits including health insurance, retirement plans, wellness programs, and other perks. Which benefit would you like to know more about?";
          break;
        case "Policies":
          assistantResponse =
            "I can help you find and understand company policies including HR policies, code of conduct, remote work guidelines, and more. What policy information are you looking for?";
          break;
        default:
          assistantResponse = `I'm here to help you with "${buttonText}". Please let me know what specific information you need.`;
      }

      const response = {
        type: "assistant",
        content: assistantResponse,
        timestamp: Date.now(),
      };
      setChatMessages((prev) => [...prev, response]);
    }, 1000);
  };

  const handleKeyPress = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleClick = async () => {
    setIsExpanded(true);
    
    // Call API to get categories
    try {
      const apiResponse = await apiService.getCategories();
      
      if (apiResponse.success && apiResponse.data) {
        const { global_description, categories: apiCategories } = apiResponse.data;
        
        // Set the welcome message from API
        setWelcomeMessage(global_description);
        
        // Set categories from API
        setCategories(apiCategories || []);
        
        // Add API message to chat using global_description
        const apiMessage = {
          type: "assistant",
          content: global_description,
          timestamp: Date.now(),
        };
        setChatMessages((prev) => [...prev, apiMessage]);
      } else {
        // Show fallback message if API fails
        const fallbackMessage = {
          type: "assistant",
          content: "Welcome! I'm ready to help with your HR queries.",
          timestamp: Date.now(),
        };
        setChatMessages((prev) => [...prev, fallbackMessage]);
        
        // Set fallback categories
        setCategories(["Leave Request", "Payslip", "Benefits", "Policies"]);
        setWelcomeMessage("Hi User! How may I help you? To start the search about HR queries, please type the short sentence in the search box or click on a related topic from the buttons below.");
      }
    } catch (error) {
      console.error('API call failed:', error);
      // Show fallback message if API fails
      const fallbackMessage = {
        type: "assistant",
        content: "Welcome! I'm ready to help with your HR queries.",
        timestamp: Date.now(),
      };
      setChatMessages((prev) => [...prev, fallbackMessage]);
      
      // Set fallback categories
      setCategories(["Leave Request", "Payslip", "Benefits", "Policies"]);
      setWelcomeMessage("Hi User! How may I help you? To start the search about HR queries, please type the short sentence in the search box or click on a related topic from the buttons below.");
    }
  };

  const handleThumbsUp = (messageIndex) => {
    console.log("Thumbs up for message:", messageIndex);
  };

  const handleThumbsDown = (messageIndex) => {
    console.log("Thumbs down for message:", messageIndex);
  };

  return (
    <>
      <style jsx>{`
        .chat-scroll-container::-webkit-scrollbar {
          width: 6px;
        }
        .chat-scroll-container::-webkit-scrollbar-track {
          background: #f1f5f9;
          border-radius: 3px;
        }
        .chat-scroll-container::-webkit-scrollbar-thumb {
          background: #cbd5e1;
          border-radius: 3px;
        }
        .chat-scroll-container::-webkit-scrollbar-thumb:hover {
          background: #94a3b8;
        }
      `}</style>
      <div
        className={`transition-all duration-300 ease-in-out ${
          isExpanded
            ? "absolute left-6 right-6 bottom-6 flex flex-col max-h-[calc(100vh-6rem)]"
            : "mx-auto w-[65%]"
        }`}
      >
        {/* Chat Messages Section - Only visible when expanded */}
        {isExpanded && (
          <div
            ref={chatContainerRef}
            className="mb-6 flex-1 overflow-y-scroll min-h-0 pr-1 chat-scroll-container"
            style={{
              scrollbarWidth: "thin",
              scrollbarColor: "#cbd5e1 #f1f5f9",
              scrollBehavior: "smooth",
              maxHeight: "calc(100vh - 170px)",
              overflowY: "auto",
              padding: "50px 10px",
            }}
          >
            {/* Initial Assistant Welcome Message - Always show */}
            <div className="flex items-center mb-4">
              <div className="bg-white rounded-xl shadow-lg p-6">
                <div className="flex items-start space-x-3">
                  <div className="w-8 h-8 bg-blue-500 rounded-full flex items-center justify-center flex-shrink-0">
                    <span className="text-white text-sm font-semibold">HR</span>
                  </div>
                  <div className="flex-1">
                    <p className="text-gray-800 text-sm leading-relaxed">
                      {welcomeMessage || "Hi User! How may I help you? To start the search about HR queries, please type the short sentence in the search box or click on a related topic from the buttons below."}
                    </p>
                  </div>
                </div>
              </div>
              {/* Thumbs buttons for welcome message - outside and centered */}
              <div className="flex justify-end space-x-1 mt-2">
                <button className="p-1 rounded transition-colors">
                  <ThumbsUp className="w-4 h-4 text-gray-400 hover:text-green-500" />
                </button>
                <button className="p-1 rounded transition-colors">
                  <ThumbsDown className="w-4 h-4 text-gray-400 hover:text-red-500" />
                </button>
              </div>
            </div>

            {/* Quick Action Buttons - Show categories from API */}
            {categories.length > 0 && (
              <div className="flex flex-wrap gap-2 mb-4">
                {categories.map((category, index) => (
                  <button
                    key={index}
                    onClick={() => handleButtonClick(category)}
                    className={`px-3 py-2 rounded-lg text-sm transition-colors ${
                      selectedButton === category
                        ? "bg-blue-500 text-white"
                        : "bg-blue-50 text-blue-700 hover:bg-blue-100"
                    }`}
                  >
                    {category}
                  </button>
                ))}
              </div>
            )}

            {/* Chat Messages */}
            {chatMessages.map((msg, index) => (
              <div key={index} className="mb-4 w-full">
                {msg.type === "assistant" ? (
                  <div className="flex justify-start w-full">
                    <div className="bg-white rounded-xl shadow-lg p-4 max-w-xs lg:max-w-md">
                      <div className="flex items-start space-x-3">
                        <div className="w-8 h-8 bg-blue-500 rounded-full flex items-center justify-center flex-shrink-0">
                          <span className="text-white text-sm font-semibold">
                            HR
                          </span>
                        </div>
                        <div className="flex-1">
                          <p className="text-gray-800 text-sm leading-relaxed">
                            {msg.content}
                          </p>
                        </div>
                      </div>
                      {/* Thumbs buttons positioned at the bottom right of the message */}
                    </div>
                    <div className="flex justify-end space-x-1 mt-2">
                      <button
                        onClick={() => handleThumbsUp(index)}
                        className="p-1 rounded transition-colors"
                      >
                        <ThumbsUp className="w-4 h-4 text-gray-400 hover:text-green-500" />
                      </button>
                      <button
                        onClick={() => handleThumbsDown(index)}
                        className="p-1 rounded transition-colors"
                      >
                        <ThumbsDown className="w-4 h-4 text-gray-400 hover:text-red-500" />
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="w-full flex justify-end">
                    <div className="bg-blue-500 text-white rounded-xl px-4 py-3 max-w-xs shadow-md">
                      <p className="text-sm">{msg.content}</p>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Input Section */}
        <div className={`relative ${isExpanded ? "flex-shrink-0" : ""}`}>
          <Input
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            onKeyPress={handleKeyPress}
            onClick={handleClick}
            placeholder="Ask HR Bot"
            style={{ background: "#C7F5FF" }}
            className={`pr-16 bg-white border-gray-200 shadow-lg rounded-[38px] text-base placeholder:text-gray-500 focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all duration-300 ${
              isExpanded ? "h-16 w-full text-lg" : "h-10 w-full"
            }`}
          />
          <Button
            onClick={handleSubmit}
            size="icon"
            style ={{background:'none',
              color: '#656565'
            }}
            className={`absolute right-3 text-white rounded-lg transition-all duration-300 ${
              isExpanded ? "top-3 w-10 h-10" : "top-1 w-7 h-7"
            }`}
            disabled={!message.trim()}
          >
            <img
              src= {SendButton}
              alt="Send"
              className={`${isExpanded ? "w-5 h-5" : "w-3 h-3"}`}
            />
          </Button>
        </div>
      </div>
    </>
  );
});

ChatInterface.displayName = "ChatInterface";

export default ChatInterface;