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
  Loader2,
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
  const [subcategories, setSubcategories] = useState([]);
  const [questions, setQuestions] = useState([]);
  const [selectedCategory, setSelectedCategory] = useState(null);
  const [selectedSubcategory, setSelectedSubcategory] = useState(null);
  const [welcomeMessage, setWelcomeMessage] = useState("");
  const [isLoadingSubcategories, setIsLoadingSubcategories] = useState(false);
  const [isLoadingQuestions, setIsLoadingQuestions] = useState(false);
  const [isLoadingAnswer, setIsLoadingAnswer] = useState(false);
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
      setSubcategories([]);
      setQuestions([]);
      setSelectedCategory(null);
      setSelectedSubcategory(null);
      setWelcomeMessage("");
      setIsLoadingSubcategories(false);
      setIsLoadingQuestions(false);
      setIsLoadingAnswer(false);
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

  const handleButtonClick = async (buttonText, buttonType = "category") => {
    // Set selected button for highlighting
    setSelectedButton(buttonText);

    // Add user message from button click
    const userMessage = {
      type: "user",
      content: buttonText,
      timestamp: Date.now(),
    };
    setChatMessages((prev) => [...prev, userMessage]);

    if (buttonType === "category") {
      // This is a main category click - fetch subcategories
      setIsLoadingSubcategories(true);
      setSelectedCategory(buttonText);
      setSubcategories([]); // Clear previous subcategories
      setQuestions([]); // Clear questions when selecting new category
      setSelectedSubcategory(null);
      
      try {
        const subcategoriesResponse = await apiService.getSubcategories(buttonText);
        
        if (subcategoriesResponse.success && subcategoriesResponse.data) {
          const { subcategories: apiSubcategories, sub_category_description } = subcategoriesResponse.data;
          
          // Set subcategories from API
          setSubcategories(apiSubcategories || []);
          
          // Create assistant response with sub_category_description
          let assistantResponse = "";
          if (sub_category_description) {
            assistantResponse = sub_category_description;
          } else {
            assistantResponse = `You've selected "${buttonText}". Please choose a subcategory below to continue.`;
          }

          const response = {
            type: "assistant",
            content: assistantResponse,
            timestamp: Date.now(),
            showSubcategories: true, // Flag to show subcategories for this message
          };
          setChatMessages((prev) => [...prev, response]);
          
        } else {
          // Handle API failure - show fallback response and no subcategories
          const fallbackResponse = {
            type: "assistant",
            content: `You've selected "${buttonText}". I'm here to help you with that.`,
            timestamp: Date.now(),
          };
          setChatMessages((prev) => [...prev, fallbackResponse]);
          setSubcategories([]);
        }
      } catch (error) {
        console.error('Error fetching subcategories:', error);
        // Handle error - show fallback response
        const errorResponse = {
          type: "assistant",
          content: `You've selected "${buttonText}". I'm here to help you with that.`,
          timestamp: Date.now(),
        };
        setChatMessages((prev) => [...prev, errorResponse]);
        setSubcategories([]);
      } finally {
        setIsLoadingSubcategories(false);
      }
    } else if (buttonType === "subcategory") {
      // This is a subcategory click - fetch questions
      setIsLoadingQuestions(true);
      setSelectedSubcategory(buttonText);
      setQuestions([]); // Clear previous questions
      
      try {
        const questionsResponse = await apiService.getQuestions(selectedCategory, buttonText);
        
        if (questionsResponse.success && questionsResponse.data) {
          const { description, questions: apiQuestions } = questionsResponse.data;
          
          // Set questions from API
          setQuestions(apiQuestions || []);
          
          // Create assistant response with description from API
          const response = {
            type: "assistant",
            content: description || `You've selected "${buttonText}" under ${selectedCategory}. Please select a question below.`,
            timestamp: Date.now(),
            showQuestions: true, // Flag to show questions for this message
          };
          setChatMessages((prev) => [...prev, response]);
          
        } else {
          // Handle API failure
          const fallbackResponse = {
            type: "assistant",
            content: `You've selected "${buttonText}" under ${selectedCategory}. How can I assist you with this specific topic?`,
            timestamp: Date.now(),
          };
          setChatMessages((prev) => [...prev, fallbackResponse]);
          setQuestions([]);
        }
      } catch (error) {
        console.error('Error fetching questions:', error);
        // Handle error - show fallback response
        const errorResponse = {
          type: "assistant",
          content: `You've selected "${buttonText}" under ${selectedCategory}. How can I assist you with this specific topic?`,
          timestamp: Date.now(),
        };
        setChatMessages((prev) => [...prev, errorResponse]);
        setQuestions([]);
      } finally {
        setIsLoadingQuestions(false);
        // REMOVED: Clear subcategories after selection - keep them visible
        // setSubcategories([]);
      }
    } else if (buttonType === "question") {
      // This is a question click - fetch answer from API
      setIsLoadingAnswer(true);
      
      try {
        const answerResponse = await apiService.getAnswer(buttonText);
        
        if (answerResponse.success && answerResponse.data) {
          // Updated to use the correct field names from the API response
          const { answer_html, matched_question } = answerResponse.data;
          
          // Process the HTML to replace template variables if needed
          let processedHtml = answer_html || "";
          if (processedHtml.includes('{{input.text}}')) {
            processedHtml = processedHtml.replace('{{input.text}}', buttonText);
          }
          
          // Create assistant response with HTML answer from API
          const assistantResponse = {
            type: "assistant",
            content: processedHtml || `Thank you for your question: "${buttonText}". Let me provide you with the relevant information.`,
            timestamp: Date.now(),
            isHtml: true, // Flag to indicate this content should be rendered as HTML
            matchedQuestion: matched_question || buttonText, // Store the matched question for reference
          };
          setChatMessages((prev) => [...prev, assistantResponse]);
          
        } else {
          // Handle API failure - show fallback response
          const fallbackResponse = {
            type: "assistant",
            content: `Thank you for your question: "${buttonText}". Let me provide you with the relevant information and steps to help you with this query.`,
            timestamp: Date.now(),
          };
          setChatMessages((prev) => [...prev, fallbackResponse]);
        }
      } catch (error) {
        console.error('Error fetching answer:', error);
        // Handle error - show fallback response
        const errorResponse = {
          type: "assistant",
          content: `Thank you for your question: "${buttonText}". I'm here to help you with that query.`,
          timestamp: Date.now(),
        };
        setChatMessages((prev) => [...prev, errorResponse]);
      } finally {
        setIsLoadingAnswer(false);
        // REMOVED: Clear questions after selection - keep them visible
        // setQuestions([]);
      }
    }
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
        
        // Set the welcome message from API - this will show in the initial welcome section
        setWelcomeMessage(global_description);
        
        // Set categories from API
        setCategories(apiCategories || []);
        
      } else {
        // Set fallback message if API fails
        setWelcomeMessage("Welcome! I'm ready to help with your HR queries.");
        
        // Set fallback categories
        setCategories(["Leave Request", "Payslip", "Benefits", "Policies"]);
      }
    } catch (error) {
      console.error('API call failed:', error);
      // Set fallback message if API fails
      setWelcomeMessage("Welcome! I'm ready to help with your HR queries.");
      
      // Set fallback categories
      setCategories(["Leave Request", "Payslip", "Benefits", "Policies"]);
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
        
        /* Enhanced styles for HTML content in messages */
        .message-html-content {
          line-height: 1.6;
        }
        .message-html-content b, 
        .message-html-content strong {
          font-weight: 600;
          color: #1f2937;
        }
        .message-html-content p {
          margin: 0.5em 0;
        }
        .message-html-content p:first-child {
          margin-top: 0;
        }
        .message-html-content p:last-child {
          margin-bottom: 0;
        }
        .message-html-content a {
          color: #3b82f6;
          text-decoration: underline;
          transition: color 0.2s;
        }
        .message-html-content a:hover {
          color: #1d4ed8;
        }
        /* Handle nested paragraphs */
        .message-html-content p p {
          margin: 0.25em 0;
        }
        /* Style lists if they exist in the HTML */
        .message-html-content ul, 
        .message-html-content ol {
          margin: 0.5em 0;
          padding-left: 1.5em;
        }
        .message-html-content li {
          margin: 0.25em 0;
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
            {/* Initial Assistant Welcome Message - Shows API response */}
            <div className="flex items-center mb-4">
              <div className="bg-white rounded-xl shadow-lg p-6">
                <div className="flex items-start space-x-3">
                  <div className="w-8 h-8 bg-blue-500 rounded-full flex items-center justify-center flex-shrink-0">
                    <span className="text-white text-sm font-semibold">HR</span>
                  </div>
                  <div className="flex-1">
                    <p className="text-gray-800 text-sm leading-relaxed">
                      {welcomeMessage || "Loading..."}
                    </p>
                  </div>
                </div>
              </div>
              <div className="flex space-x-1">
                <button className="p-1 rounded transition-colors">
                  <ThumbsUp className="w-4 h-4 text-gray-400 hover:text-green-500" />
                </button>
                <button className="p-1 rounded transition-colors">
                  <ThumbsDown className="w-4 h-4 text-gray-400 hover:text-red-500" />
                </button>
              </div>
            </div>

            {/* Quick Action Buttons - Show categories from API below the welcome message */}
            {categories.length > 0 && (
              <div className="flex flex-wrap gap-2 mb-4">
                {categories.map((category, index) => (
                  <button
                    key={index}
                    onClick={() => handleButtonClick(category, "category")}
                    disabled={isLoadingSubcategories}
                    className={`px-3 py-2 rounded-lg text-sm transition-colors flex items-center gap-2 ${
                      selectedButton === category
                        ? "bg-blue-500 text-white"
                        : "bg-blue-50 text-blue-700 hover:bg-blue-100"
                    } ${isLoadingSubcategories ? 'opacity-50 cursor-not-allowed' : ''}`}
                  >
                    {isLoadingSubcategories && selectedButton === category && (
                      <Loader2 className="w-3 h-3 animate-spin" />
                    )}
                    {category}
                  </button>
                ))}
              </div>
            )}

            {/* Chat Messages */}
            {chatMessages.map((msg, index) => (
              <div key={index} className="mb-4 w-full">
                {msg.type === "assistant" ? (
                  <div>
                    <div className="flex items-center space-x-2">
                      <div className="bg-white rounded-xl shadow-lg p-6 max-w-[80%]">
                        <div className="flex items-start space-x-3">
                          <div className="w-8 h-8 bg-blue-500 rounded-full flex items-center justify-center flex-shrink-0">
                            <span className="text-white text-sm font-semibold">HR</span>
                          </div>
                          <div className="flex-1">
                            {/* Conditionally render HTML or plain text */}
                            {msg.isHtml ? (
                              <div 
                                className="text-gray-800 text-sm leading-relaxed message-html-content"
                                dangerouslySetInnerHTML={{ __html: msg.content }}
                              />
                            ) : (
                              <p className="text-gray-800 text-sm leading-relaxed">
                                {msg.content}
                              </p>
                            )}
                          </div>
                        </div>
                      </div>
                      {/* Feedback buttons on the side of the message box */}
                      <div className="flex space-x-1 pt-2">
                        <button 
                          className="p-1 rounded transition-colors"
                          onClick={() => handleThumbsUp(index)}
                        >
                          <ThumbsUp className="w-4 h-4 text-gray-400 hover:text-green-500" />
                        </button>
                        <button 
                          className="p-1 rounded transition-colors"
                          onClick={() => handleThumbsDown(index)}
                        >
                          <ThumbsDown className="w-4 h-4 text-gray-400 hover:text-red-500" />
                        </button>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="w-full flex justify-end">
                    <div className="bg-blue-500 text-white rounded-xl px-4 py-3 max-w-xs shadow-md">
                      <p className="text-sm">{msg.content}</p>
                    </div>
                  </div>
                )}
                
                {/* Show subcategory buttons outside the message section */}
                {msg.type === "assistant" && 
                 msg.showSubcategories && 
                 subcategories.length > 0 && 
                 selectedCategory && 
                 index === chatMessages.length - 1 && // Only show for the latest message
                 !isLoadingSubcategories && (
                  <div className="flex flex-wrap gap-2 mt-4 mb-4">
                    {subcategories.map((subcategory, subIndex) => (
                      <button
                        key={subIndex}
                        onClick={() => handleButtonClick(subcategory, "subcategory")}
                        disabled={isLoadingQuestions}
                        className={`px-3 py-2 rounded-lg text-sm transition-colors flex items-center gap-2 ${
                          selectedButton === subcategory
                            ? "bg-blue-500 text-white"
                            : "bg-blue-50 text-blue-700 hover:bg-blue-100"
                        } ${isLoadingQuestions ? 'opacity-50 cursor-not-allowed' : ''}`}
                      >
                        {isLoadingQuestions && selectedButton === subcategory && (
                          <Loader2 className="w-3 h-3 animate-spin" />
                        )}
                        {subcategory}
                      </button>
                    ))}
                  </div>
                )}

                {/* Show question list outside the message section */}
                {msg.type === "assistant" && 
                 msg.showQuestions && 
                 questions.length > 0 && 
                 selectedSubcategory && 
                 index === chatMessages.length - 1 && // Only show for the latest message
                 !isLoadingQuestions && (
                  <div className="mt-4 mb-4">
                    <div className="bg-gray-50 rounded-lg p-4">
                      <h4 className="text-sm font-medium text-gray-700 mb-3">
                        Please select the question that best answers your concern
                      </h4>
                      <ol className="space-y-2">
                        {questions.map((question, questionIndex) => (
                          <li key={questionIndex}>
                            <button
                              onClick={() => handleButtonClick(question, "question")}
                              disabled={isLoadingAnswer}
                              className={`w-full text-left px-3 py-2 rounded-md text-sm transition-colors hover:bg-white hover:shadow-sm flex items-start justify-between group ${
                                selectedButton === question
                                  ? "bg-blue-50 text-blue-700"
                                  : "text-gray-700"
                              } ${isLoadingAnswer ? 'opacity-50 cursor-not-allowed' : ''}`}
                            >
                              <span className="flex items-start">
                                <span className="text-gray-400 mr-2 flex-shrink-0 mt-0.5">
                                  {questionIndex + 1}.
                                </span>
                                <span className="leading-relaxed">{question}</span>
                              </span>
                              <div className="flex items-center space-x-1">
                                {isLoadingAnswer && selectedButton === question && (
                                  <Loader2 className="w-4 h-4 animate-spin text-gray-400 mr-1" />
                                )}
                                <svg 
                                  className="w-4 h-4 text-gray-400 group-hover:text-gray-600 flex-shrink-0" 
                                  fill="none" 
                                  stroke="currentColor" 
                                  viewBox="0 0 24 24"
                                >
                                  <path 
                                    strokeLinecap="round" 
                                    strokeLinejoin="round" 
                                    strokeWidth={2} 
                                    d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" 
                                  />
                                </svg>
                              </div>
                            </button>
                          </li>
                        ))}
                      </ol>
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