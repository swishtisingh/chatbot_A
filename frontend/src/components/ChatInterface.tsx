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
  Mic,
} from "lucide-react";
import { marked } from 'marked';
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  useState,
  useEffect,
  useImperativeHandle,
  forwardRef,
  useRef,
} from "react";
import SendButton from "@/assets/Send Button.svg";
import Sparkle from "@/assets/Sparkle.svg";
import { apiService, createNewSession } from "@/services/apiService";
import { useTranslation } from "@/utils/translations";
import { useToast } from "@/hooks/use-toast";
import { decodeHtml64 } from "@/utils/html64Decoder";

interface ChatInterfaceProps {
  isExpanded: boolean;
  setIsExpanded: (expanded: boolean) => void;
  selectedLanguage: string;
  onHistoryUpdate?: () => void;
  onSessionCreated?: (sessionId: string) => void;
}

const ChatInterface = forwardRef<any, ChatInterfaceProps>(
  ({ isExpanded, setIsExpanded, selectedLanguage, onHistoryUpdate, onSessionCreated }, ref) => {
    const { t } = useTranslation(selectedLanguage);
    const { toast } = useToast();
    const [message, setMessage] = useState("");
    const [chatMessages, setChatMessages] = useState([]);

    // Selection state
    const [selectedCategory, setSelectedCategory] = useState(null);
    const [selectedSubcategory, setSelectedSubcategory] = useState(null);
    const [selectedQuestion, setSelectedQuestion] = useState(null);

    // Suggestions state
    const [suggestions, setSuggestions] = useState([]);
    const [showSuggestions, setShowSuggestions] = useState(false);
    const [isLoadingSuggestions, setIsLoadingSuggestions] = useState(false);
    const [selectedSuggestionIndex, setSelectedSuggestionIndex] = useState(-1);

    // Data state
    const [categories, setCategories] = useState([]);
    const [subcategories, setSubcategories] = useState([]);
    const [questions, setQuestions] = useState([]);
    const [welcomeMessage, setWelcomeMessage] = useState("");
    const [welcomeMessageId, setWelcomeMessageId] = useState(null);

    // Loading state
    const [isLoadingSubcategories, setIsLoadingSubcategories] = useState(false);
    const [isLoadingQuestions, setIsLoadingQuestions] = useState(false);
    const [isLoadingAnswer, setIsLoadingAnswer] = useState(false);
    const [isLoadingUserQuery, setIsLoadingUserQuery] = useState(false); // New loading state for user queries
    const [isLoadingSession, setIsLoadingSession] = useState(false); // Loading state for session messages

    // Button disable state
    const [isCategoryDisabled, setIsCategoryDisabled] = useState(false);
    const [isSubcategoryDisabled, setIsSubcategoryDisabled] = useState(false);
    const [clickedQuestions, setClickedQuestions] = useState([]);

    // Feedback state
    const [feedbackState, setFeedbackState] = useState({});
    const [feedbackModalOpen, setFeedbackModalOpen] = useState(false);
    const [feedbackModalData, setFeedbackModalData] = useState({
      messageIndex: null,
      rating: null,
      comments: "",
    });
    const [feedbackError, setFeedbackError] = useState("");

    // Speech recognition state
    const [isListening, setIsListening] = useState(false);
    const [recognition, setRecognition] = useState(null);

    const chatContainerRef = useRef(null);
    const inputRef = useRef(null);
    const suggestionsRef = useRef(null);
    const debounceTimeoutRef = useRef(null);
    const shouldShowSuggestionsRef = useRef(true);
    const hasCalledHistoryUpdateRef = useRef(false);

    // Function to convert markdown links to HTML
    const convertMarkdownLinksToHtml = (text) => {
      // Regular expression to match markdown links: [text](url)
      const markdownLinkRegex = /\[([^\]]+)\]\(([^)]+)\)/g;

      return text.replace(markdownLinkRegex, (match, linkText, url) => {
        // Ensure the URL is properly formatted
        let formattedUrl = url;
        if (!url.startsWith("http://") && !url.startsWith("https://")) {
          // If it's a relative URL or doesn't have a protocol, you might want to handle it
          // For now, we'll assume it should be https if no protocol is provided
          if (!url.startsWith("//")) {
            formattedUrl = url; // Keep as is for now
          }
        }

        return `<a href="${formattedUrl}" target="_blank" rel="noopener noreferrer">${linkText}</a>`;
      });
    };

    // Function to check if text contains markdown links
    const hasMarkdownLinks = (text) => {
      const markdownLinkRegex = /\[([^\]]+)\]\(([^)]+)\)/;
      return markdownLinkRegex.test(text);
    };

    // Function to process message content (handle HTML entities, markdown, etc.)
    const processMessageContent = (text) => {
      if (!text) return { content: '', isHtml: false };

      // Decode any HTML64/base64-wrapped content before further processing
      const decoded = decodeHtml64(text);
      let processed = decoded;

      // Remove surrounding quotes if present
      if (processed.startsWith('"') && processed.endsWith('"')) {
        processed = processed.slice(1, -1);
      }

      // Decode HTML entities
      const decodeHtmlEntities = (str) => {
        const textarea = document.createElement('textarea');
        textarea.innerHTML = str;
        return textarea.value;
      };
      processed = decodeHtmlEntities(processed);

      // Replace escaped newlines with actual newlines
      processed = processed.replace(/\\n/g, '\n');

      // Check if content already has HTML tags
      const hasHtmlTags = /<[^>]+>/.test(processed);

      if (hasHtmlTags) {
        // Content already has HTML tags, ensure links open in new tab
        const tempDiv = document.createElement('div');
        tempDiv.innerHTML = processed;

        // Find all anchor tags and add target="_blank" if not present
        const links = tempDiv.querySelectorAll('a');
        links.forEach(link => {
          const href = link.getAttribute('href');

          // Only modify if href exists and is not empty
          if (href && href !== 'undefined' && href.trim() !== '') {
            if (!link.getAttribute('target')) {
              link.setAttribute('target', '_blank');
              link.setAttribute('rel', 'noopener noreferrer');
            }
          } else {
            console.warn('Found link with invalid href:', link.outerHTML);
          }
        });

        return { content: tempDiv.innerHTML, isHtml: true };
      }

      // Check if content has markdown formatting
      const hasMarkdown = /(\*\*|##|#{1,6}\s|^\d+\.\s|^[-*]\s|\[.+\]\(.+\))/m.test(processed);

      if (hasMarkdown || processed.includes('\n')) {
        // Use marked library to convert markdown to HTML
        try {
          // Configure custom renderer to open links in new tab
          const renderer = new marked.Renderer();
          const originalLinkRenderer = renderer.link.bind(renderer);

          renderer.link = function(href: any, title?: any, text?: any) {
            // Handle both old and new marked API - check if href is an object (new API)
            let url, linkTitle, linkText;
            if (typeof href === 'object' && href !== null) {
              // New marked API (v4+)
              url = href.href || '';
              linkTitle = href.title || '';
              linkText = href.text || '';
            } else {
              // Old marked API
              url = href || '';
              linkTitle = title || '';
              linkText = text || '';
            }

            // Ensure url is not empty and is valid
            if (!url || url === 'undefined') {
              console.warn('Invalid link URL:', { href, title, text });
              return linkText; // Return just the text if URL is invalid
            }

            const titleAttr = linkTitle ? ` title="${linkTitle}"` : '';
            return `<a href="${url}"${titleAttr} target="_blank" rel="noopener noreferrer">${linkText}</a>`;
          };

          // Configure marked options
          const html = marked.parse(processed, {
            breaks: true, // Convert line breaks to <br>
            gfm: true, // GitHub Flavored Markdown
            renderer: renderer
          });

          return { content: html, isHtml: true };
        } catch (error) {
          console.error('Error parsing markdown:', error);
          // Fallback to plain text
          return { content: processed, isHtml: false };
        }
      }

      // Plain text without markdown
      return { content: processed, isHtml: false };
    };

    // Function to convert markdown tables to HTML
    const convertMarkdownTableToHtml = (text) => {
      const lines = text.split('\n');
      let html = '';
      let inTable = false;
      let tableRows = [];

      for (let i = 0; i < lines.length; i++) {
        const line = lines[i].trim();

        if (line.includes('|') && line.split('|').filter(cell => cell.trim()).length > 0) {
          // This looks like a table row
          const cells = line.split('|').filter(cell => cell.trim());

          // Check if this is a separator line (contains only dashes and spaces)
          if (cells.every(cell => /^[\s-:]+$/.test(cell))) {
            // Skip separator line
            continue;
          }

          if (!inTable) {
            html += '<table border="1" cellpadding="5" cellspacing="0" style="width:100%">';
            inTable = true;
          }

          const cellTag = tableRows.length === 0 ? 'th' : 'td';
          html += '<tr>';
          cells.forEach(cell => {
            html += `<${cellTag}>${cell.trim()}</${cellTag}>`;
          });
          html += '</tr>';
          tableRows.push(cells);
        } else {
          // Not a table row
          if (inTable) {
            html += '</table>';
            inTable = false;
            tableRows = [];
          }

          if (line) {
            // Check if this line has markdown bold
            let processedLine = line.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');
            // Convert markdown links
            if (hasMarkdownLinks(processedLine)) {
              processedLine = convertMarkdownLinksToHtml(processedLine);
            }
            html += `<p>${processedLine}</p>`;
          }
        }
      }

      if (inTable) {
        html += '</table>';
      }

      return html;
    };

    // Debounced search for suggestions
    const debouncedSearch = async (query) => {
      // Clear existing timeout
      if (debounceTimeoutRef.current) {
        clearTimeout(debounceTimeoutRef.current);
      }

      // Set new timeout
      debounceTimeoutRef.current = setTimeout(async () => {
        if (query.trim().length >= 1) {
          // Only search if query has at least 1 character
          setIsLoadingSuggestions(true);
          try {
            // Map the UI language to the API language code
            const languageCode = selectedLanguage === "Japanese" ? "ja" : "en";
            const response = await apiService.getSuggestions(query.trim(), languageCode);

            // Only update suggestions if we should still show them (not cancelled by submit)
            if (response.success && shouldShowSuggestionsRef.current) {
              setSuggestions(response.suggestions);
              setShowSuggestions(true);
            } else {
              setSuggestions([]);
              setShowSuggestions(false);
            }
          } catch (error) {
            console.error("Error fetching suggestions:", error);
            setSuggestions([]);
            setShowSuggestions(false);
          } finally {
            setIsLoadingSuggestions(false);
          }
        } else {
          setSuggestions([]);
          setShowSuggestions(false);
          setIsLoadingSuggestions(false);
        }
      }, 300); // 300ms delay
    };

    // Handle suggestion selection
    const handleSuggestionClick = (suggestion) => {
      // Close suggestions dropdown
      setShowSuggestions(false);
      setSuggestions([]);
      setSelectedSuggestionIndex(-1);
      // Directly submit the suggestion message
      handleSubmit(suggestion);
    };

    // Smooth scroll function
    const smoothScrollToBottom = () => {
      if (chatContainerRef.current) {
        const container = chatContainerRef.current;
        const targetScrollTop = container.scrollHeight - container.clientHeight;
        const startScrollTop = container.scrollTop;
        const distance = targetScrollTop - startScrollTop;

        // Duration for smooth scroll (in milliseconds)
        const duration = 800; // Adjust this value to make it slower or faster
        const startTime = performance.now();

        const animateScroll = (currentTime) => {
          const elapsed = currentTime - startTime;
          const progress = Math.min(elapsed / duration, 1);

          // Easing function for smooth animation (ease-out)
          const easeOut = 1 - Math.pow(1 - progress, 3);

          container.scrollTop = startScrollTop + distance * easeOut;

          if (progress < 1) {
            requestAnimationFrame(animateScroll);
          }
        };

        requestAnimationFrame(animateScroll);
      }
    };

    // Auto-scroll to bottom when new messages are added with smooth animation
    useEffect(() => {
      if (chatMessages.length > 0) {
        // Small delay to ensure DOM is updated before scrolling
        setTimeout(() => {
          smoothScrollToBottom();
        }, 100);
      }
    }, [chatMessages]);

    // Handle clicking outside suggestions to close them
    useEffect(() => {
      const handleClickOutside = (event) => {
        if (
          suggestionsRef.current &&
          !suggestionsRef.current.contains(event.target) &&
          inputRef.current &&
          !inputRef.current.contains(event.target)
        ) {
          setShowSuggestions(false);
          setSuggestions([]);
          setSelectedSuggestionIndex(-1);
        }
      };

      if (showSuggestions) {
        document.addEventListener("mousedown", handleClickOutside);
        return () => {
          document.removeEventListener("mousedown", handleClickOutside);
        };
      }
    }, [showSuggestions]);

    // Clean up timeout on unmount
    useEffect(() => {
      return () => {
        if (debounceTimeoutRef.current) {
          clearTimeout(debounceTimeoutRef.current);
        }
      };
    }, []);

    // Initialize speech recognition
    useEffect(() => {
      if (typeof window !== 'undefined') {
        const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
        if (SpeechRecognition) {
          const recognitionInstance = new SpeechRecognition();
          recognitionInstance.continuous = true; // Changed to true for continuous listening
          recognitionInstance.interimResults = true;

          // Set language based on selected language
          recognitionInstance.lang = selectedLanguage === "Japanese" ? "ja-JP" : "en-US";

          recognitionInstance.onresult = (event: any) => {
            const transcript = Array.from(event.results)
              .map((result: any) => result[0])
              .map((result) => result.transcript)
              .join('');
            setMessage(transcript);
          };

          recognitionInstance.onerror = (event: any) => {
            console.error('Speech recognition error:', event.error);
            // Only stop listening on critical errors, not on no-speech
            if (event.error !== 'no-speech') {
              setIsListening(false);
            }
          };

          recognitionInstance.onend = () => {
            // Only set listening to false if it was manually stopped
            // Otherwise, restart it to keep continuous listening
            if (isListening && recognitionInstance) {
              try {
                recognitionInstance.start();
              } catch (e) {
                // console.log('Recognition restart prevented:', e);
              }
            }
          };

          setRecognition(recognitionInstance);
        }
      }
    }, [selectedLanguage]);

    // Handle microphone toggle
    const handleMicToggle = () => {
      if (!recognition) {
        toast({
          title: t("speechNotSupported") || "Speech Recognition Not Supported",
          description: t("speechNotSupportedDesc") || "Your browser doesn't support speech recognition.",
          variant: "destructive",
        });
        return;
      }

      if (isListening) {
        recognition.stop();
        setIsListening(false);
      } else {
        recognition.start();
        setIsListening(true);
      }
    };

    // Expose reset function to parent components
    useImperativeHandle(ref, () => ({
      resetChat: () => {
        setChatMessages([]);
        setMessage("");
        setSelectedCategory(null);
        setSelectedSubcategory(null);
        setSelectedQuestion(null);
        setCategories([]);
        setSubcategories([]);
        setQuestions([]);
        setWelcomeMessage("");
        setIsLoadingSubcategories(false);
        setIsLoadingQuestions(false);
        setIsLoadingAnswer(false);
        setIsLoadingUserQuery(false);
        setIsLoadingSession(false);
        setIsCategoryDisabled(false);
        setIsSubcategoryDisabled(false);
        setClickedQuestions([]);
        // Clear feedback state
        setFeedbackState({});
        // Clear suggestion state
        setSuggestions([]);
        setShowSuggestions(false);
        setIsLoadingSuggestions(false);
        setSelectedSuggestionIndex(-1);
        // Clear debounce timeout
        if (debounceTimeoutRef.current) {
          clearTimeout(debounceTimeoutRef.current);
        }
        // Reset history update flag for new session
        hasCalledHistoryUpdateRef.current = false;
      },
      loadSessionMessages: (sessionData) => {
        // Check if this is a loading state
        if (sessionData.isLoading) {
          setIsLoadingSession(true);
          // Reset the chat first
          setChatMessages([]);
          setMessage("");
          setSelectedCategory(null);
          setSelectedSubcategory(null);
          setSelectedQuestion(null);
          setCategories([]);
          setSubcategories([]);
          setQuestions([]);
          setWelcomeMessage("");
          setFeedbackState({});
          return;
        }

        // Loading complete
        setIsLoadingSession(false);

        // Reset the chat first
        setChatMessages([]);
        setMessage("");
        setSelectedCategory(null);
        setSelectedSubcategory(null);
        setSelectedQuestion(null);
        setCategories([]);
        setSubcategories([]);
        setQuestions([]);
        setWelcomeMessage("");
        setFeedbackState({});

        // Mark history as already updated since we're loading an existing session
        hasCalledHistoryUpdateRef.current = true;

        // Transform the session messages to chat messages format
        const transformedMessages = sessionData.messages.map((msg) => {
          // Process the message content to handle HTML, markdown tables, etc.
          const { content, isHtml } = msg.role === "user"
            ? { content: msg.message_text, isHtml: false }
            : processMessageContent(msg.message_text);

          return {
            type: msg.role === "user" ? "user" : "assistant",
            content: content,
            timestamp: new Date(msg.created_utc).getTime(),
            isHtml: isHtml,
            messageId: msg.id, // Include message ID from API
          };
        });

        setChatMessages(transformedMessages);
      },
    }));

    // Updated handleSubmit function to use the new /ask API
    const handleSubmit = async (messageToSend?: string) => {
      const textToSend = messageToSend || message;
      if (textToSend.trim()) {
        // Clear any pending debounce timeout to prevent suggestions from appearing after submit
        if (debounceTimeoutRef.current) {
          clearTimeout(debounceTimeoutRef.current);
          debounceTimeoutRef.current = null;
        }

        // Disable suggestions to prevent in-flight API requests from updating the UI
        shouldShowSuggestionsRef.current = false;

        // Stop speech recognition if it's active
        if (isListening && recognition) {
          recognition.stop();
          setIsListening(false);
        }

        // Close suggestions when submitting
        setShowSuggestions(false);
        setSuggestions([]);
        setSelectedSuggestionIndex(-1);

        // Disable category and subcategory buttons when new message comes
        setIsCategoryDisabled(true);
        setIsSubcategoryDisabled(true);

        // Add user message
        const userMessage = {
          type: "user",
          content: textToSend.trim(),
          timestamp: Date.now(),
        };
        setChatMessages((prev) => [...prev, userMessage]);

        // Store the current message and clear the input
        const currentMessage = textToSend.trim();
        setMessage("");

        // Set loading state
        setIsLoadingUserQuery(true);

        try {
          // Map the UI language to the API language code
          const languageCode = selectedLanguage === "Japanese" ? "ja" : "en";

          // Call the new /ask API with the selected language
          const askResponse = await apiService.askQuestion(
            currentMessage,
            languageCode
          );

          if (askResponse.success && askResponse.data) {
            const { answer, confidence, source, mode, message_id } = askResponse.data;

            // Trigger history update callback only once for the first message in a new session
            if (onHistoryUpdate && !hasCalledHistoryUpdateRef.current) {
              onHistoryUpdate();
              hasCalledHistoryUpdateRef.current = true;
            }

            // Process the answer using the markdown parser
            const processed = processMessageContent(answer);
            const processedAnswer = processed.content;
            const isHtmlContent = processed.isHtml;

            // Create assistant response with the processed answer
            const assistantResponse = {
              type: "assistant",
              content: processedAnswer,
              timestamp: Date.now(),
              confidence: confidence,
              source: source,
              mode: mode,
              isHtml: isHtmlContent,
              messageId: message_id, // Store message ID from API response
            };
            setChatMessages((prev) => [...prev, assistantResponse]);
          } else {
            // Handle API failure - show fallback response
            const fallbackMessage = selectedLanguage === "Japanese"
              ? "お問い合わせいただきありがとうございます。大変恐縮ですが、ご質問の内容を正確に理解できませんでした。お手数ですが、もう少し詳しくご説明いただくか、言い換えていただけますでしょうか。より適切にサポートさせていただきます。"
              : "Thank you for contacting us. I'm very sorry, but I couldn't understand your question correctly. I apologize for the inconvenience, but could you please explain it in more detail or rephrase it? We will support you more appropriately.";

            const fallbackResponse = {
              type: "assistant",
              content: fallbackMessage,
              timestamp: Date.now(),
            };
            setChatMessages((prev) => [...prev, fallbackResponse]);
          }
        } catch (error) {
          console.error("Error asking question:", error);
          // Handle error - show error response
          const errorMessage = selectedLanguage === "Japanese"
            ? "お問い合わせいただきありがとうございます。大変恐縮ですが、ご質問の内容を正確に理解できませんでした。お手数ですが、もう少し詳しくご説明いただくか、言い換えていただけますでしょうか。より適切にサポートさせていただきます。"
            : "Thank you for contacting us. I'm very sorry, but I couldn't understand your question correctly. I apologize for the inconvenience, but could you please explain it in more detail or rephrase it? We will support you more appropriately.";

          const errorResponse = {
            type: "assistant",
            content: errorMessage,
            timestamp: Date.now(),
          };
          setChatMessages((prev) => [...prev, errorResponse]);
        } finally {
          setIsLoadingUserQuery(false);
        }
      }
    };

    const handleButtonClick = async (buttonText, buttonType = "category") => {
      // Check if button section has already been disabled and return early if so
      if (buttonType === "category" && isCategoryDisabled) {
        return;
      }
      if (buttonType === "subcategory" && isSubcategoryDisabled) {
        return;
      }
      if (buttonType === "question" && clickedQuestions.includes(buttonText)) {
        return;
      }

      // Disable button section based on type
      if (buttonType === "category") {
        setIsCategoryDisabled(true);
      } else if (buttonType === "subcategory") {
        setIsSubcategoryDisabled(true);
      } else if (buttonType === "question") {
        setClickedQuestions((prev) => [...prev, buttonText]);
      }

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
        // Reset subcategory and question selections when selecting new category
        setSelectedSubcategory(null);
        setSelectedQuestion(null);
        setSubcategories([]); // Clear previous subcategories
        setQuestions([]); // Clear questions when selecting new category

        try {
          // Map the UI language to the API language code
          const languageCode = selectedLanguage === "Japanese" ? "ja" : "en";
          const subcategoriesResponse = await apiService.getSubcategories(
            buttonText,
            languageCode
          );

          if (subcategoriesResponse.success && subcategoriesResponse.data) {
            const {
              subcategories: apiSubcategories,
              sub_category_description,
              message_id,
            } = subcategoriesResponse.data;

            // Set subcategories from API
            setSubcategories(apiSubcategories || []);

            // Create assistant response with sub_category_description
            let assistantResponse = "";
            if (sub_category_description) {
              assistantResponse = sub_category_description;
            } else {
              // assistantResponse = `You've selected "${buttonText}". Please choose a subcategory below to continue.`;
            }

            const response = {
              type: "assistant",
              content: assistantResponse,
              timestamp: Date.now(),
              showSubcategories: true, // Flag to show subcategories for this message
              messageId: message_id, // Include message ID from API
            };
            setChatMessages((prev) => [...prev, response]);

            // Trigger history update callback after successful subcategories fetch
            if (onHistoryUpdate) {
              onHistoryUpdate();
            }
          } else {
            // Handle API failure - show fallback response and no subcategories
            const fallbackMessage = selectedLanguage === "Japanese"
              ? "ご選択いただきありがとうございます。しかし、ご不便をおかけして申し訳ございません。"
              : "Thank You for the selection. But I apologize for the inconvenience.";

            const fallbackResponse = {
              type: "assistant",
              content: fallbackMessage,
              timestamp: Date.now(),
            };
            setChatMessages((prev) => [...prev, fallbackResponse]);
            setSubcategories([]);
          }
        } catch (error) {
          console.error("Error fetching subcategories:", error);
          // Handle error - show fallback response
          const errorMessage = selectedLanguage === "Japanese"
            ? "ご選択いただきありがとうございます。しかし、ご不便をおかけして申し訳ございません。"
            : "Thank You for the selection. But I apologize for the inconvenience.";

          const errorResponse = {
            type: "assistant",
            content: errorMessage,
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
        // Reset question selection when selecting new subcategory
        setSelectedQuestion(null);
        setQuestions([]); // Clear previous questions

        try {
          // Map the UI language to the API language code
          const languageCode = selectedLanguage === "Japanese" ? "ja" : "en";
          const questionsResponse = await apiService.getQuestions(
            selectedCategory,
            buttonText,
            languageCode
          );

          if (questionsResponse.success && questionsResponse.data) {
            const { description, questions: apiQuestions, message_id } =
              questionsResponse.data;

            // Set questions from API
            setQuestions(apiQuestions || []);

            // Create assistant response without description (it will show with questions)
            const response = {
              type: "assistant",
              content: "",
              timestamp: Date.now(),
              showQuestions: true, // Flag to show questions for this message
              messageId: message_id, // Include message ID from API
            };
            setChatMessages((prev) => [...prev, response]);
          } else {
            // Handle API failure
            const fallbackMessage = selectedLanguage === "Japanese"
              ? "ご選択いただきありがとうございます。しかし、ご不便をおかけして申し訳ございません。"
              : "Thank You for the selection. But I apologize for the inconvenience.";

            const fallbackResponse = {
              type: "assistant",
              content: fallbackMessage,
              timestamp: Date.now(),
            };
            setChatMessages((prev) => [...prev, fallbackResponse]);
            setQuestions([]);
          }
        } catch (error) {
          console.error("Error fetching questions:", error);
          // Handle error - show fallback response
          const errorMessage = selectedLanguage === "Japanese"
            ? "ご選択いただきありがとうございます。しかし、ご不便をおかけして申し訳ございません。"
            : "Thank You for the selection. But I apologize for the inconvenience.";

          const errorResponse = {
            type: "assistant",
            content: errorMessage,
            timestamp: Date.now(),
          };
          setChatMessages((prev) => [...prev, errorResponse]);
          setQuestions([]);
        } finally {
          setIsLoadingQuestions(false);
          // Keep subcategories visible after selection - no clearing
        }
      } else if (buttonType === "question") {
        // This is a question click - fetch answer from API
        setIsLoadingAnswer(true);
        setSelectedQuestion(buttonText);

        try {
          // Map the UI language to the API language code
          const languageCode = selectedLanguage === "Japanese" ? "ja" : "en";
          const answerResponse = await apiService.getAnswer(buttonText, languageCode);

          if (answerResponse.success && answerResponse.data) {
            // Updated to use the correct field names from the API response
            const { answer_html, matched_question, message_id } = answerResponse.data;

            // Process the HTML to replace template variables if needed
            let processedHtml = answer_html || "";
            if (processedHtml.includes("{{input.text}}")) {
              processedHtml = processedHtml.replace(
                "{{input.text}}",
                buttonText
              );
            }

            // Process the content using markdown parser
            const processed = processMessageContent(processedHtml);

            // Use processed content, or fallback to original processedHtml if processing returned empty
            // Only use defaultMessage if both are empty
            const finalContent = processed.content || processedHtml || "";
            
            const assistantResponse = {
              type: "assistant",
              content: finalContent || (selectedLanguage === "Japanese"
                ? "ご選択いただきありがとうございます。しかし、ご不便をおかけして申し訳ございません。"
                : "Thank You for the selection. But I apologize for the inconvenience."),
              timestamp: Date.now(),
              isHtml: processed.isHtml || (processedHtml && processedHtml.includes('<')), // Use the isHtml value from processed result
              matchedQuestion: matched_question || buttonText, // Store the matched question for reference
              messageId: message_id, // Include message ID from API
            };
            setChatMessages((prev) => [...prev, assistantResponse]);
          } else {
            // Handle API failure - show fallback response
            const fallbackMessage = selectedLanguage === "Japanese"
              ? "ご選択いただきありがとうございます。しかし、ご不便をおかけして申し訳ございません。"
              : "Thank You for the selection. But I apologize for the inconvenience.";

            const fallbackResponse = {
              type: "assistant",
              content: fallbackMessage,
              timestamp: Date.now(),
            };
            setChatMessages((prev) => [...prev, fallbackResponse]);
          }
        } catch (error) {
          console.error("Error fetching answer:", error);
          // Handle error - show fallback response
          const errorMessage = selectedLanguage === "Japanese"
            ? "ご選択いただきありがとうございます。しかし、ご不便をおかけして申し訳ございません。"
            : "Thank You for the selection. But I apologize for the inconvenience.";

          const errorResponse = {
            type: "assistant",
            content: errorMessage,
            timestamp: Date.now(),
          };
          setChatMessages((prev) => [...prev, errorResponse]);
        } finally {
          setIsLoadingAnswer(false);
          // Keep questions visible after selection - no clearing
        }
      }
    };

    const handleKeyPress = (e) => {
      if (showSuggestions && suggestions.length > 0) {
        if (e.key === "ArrowDown") {
          e.preventDefault();
          setSelectedSuggestionIndex((prev) =>
            prev < suggestions.length - 1 ? prev + 1 : prev
          );
        } else if (e.key === "ArrowUp") {
          e.preventDefault();
          setSelectedSuggestionIndex((prev) => (prev > 0 ? prev - 1 : -1));
        } else if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          if (
            selectedSuggestionIndex >= 0 &&
            selectedSuggestionIndex < suggestions.length
          ) {
            // Select the highlighted suggestion
            handleSuggestionClick(suggestions[selectedSuggestionIndex]);
          } else {
            // Submit the current message
            handleSubmit();
          }
        } else if (e.key === "Escape") {
          e.preventDefault();
          setShowSuggestions(false);
          setSuggestions([]);
          setSelectedSuggestionIndex(-1);
        }
      } else if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSubmit();
      }
    };

    // Handle input change with suggestion search
    const handleInputChange = (e) => {
      const value = e.target.value;
      setMessage(value);

      // Re-enable suggestions when user starts typing again
      shouldShowSuggestionsRef.current = true;

      // Reset suggestion selection when typing
      setSelectedSuggestionIndex(-1);

      // Trigger debounced search for suggestions
      if (isExpanded) {
        debouncedSearch(value);
      }
    };

    const handleClick = async () => {
      // Only call API and set up initial state if not already expanded
      if (!isExpanded) {
        setIsExpanded(true);

        // Reset history update flag for new session
        hasCalledHistoryUpdateRef.current = false;

        // Create a new session when user clicks the input box
        try {
          const sessionResponse = await createNewSession();
          if (sessionResponse.success && sessionResponse.sessionId) {
            // console.log('New session created on input click:', sessionResponse.sessionId);
            // Notify parent component about the new session
            if (onSessionCreated) {
              onSessionCreated(sessionResponse.sessionId);
            }
          } else {
            console.error('Failed to create session:', sessionResponse.message);
          }
        } catch (error) {
          console.error('Error creating session:', error);
        }

        // Call API to get categories
        try {
          // Map the UI language to the API language code
          const languageCode = selectedLanguage === "Japanese" ? "ja" : "en";
          const apiResponse = await apiService.getCategories(languageCode);

          if (apiResponse.success && apiResponse.data) {
            const { global_description, categories: apiCategories, message_id } =
              apiResponse.data;

            // Set the welcome message from API - this will show in the initial welcome section
            setWelcomeMessage(global_description);
            setWelcomeMessageId(message_id);

            // Set categories from API
            setCategories(apiCategories || []);
          } else {
            // Set fallback message if API fails
            setWelcomeMessage(t("fallbackWelcome"));
          }
        } catch (error) {
          console.error("API call failed:", error);
          // Set fallback message if API fails
          setWelcomeMessage(t("fallbackWelcome"));

          // Set fallback categories
          setCategories([
            t("leaveRequest"),
            t("payslip"),
            t("benefits"),
            t("policies"),
          ]);
        }
      }
      // If already expanded, do nothing - just allow normal input focus
    };

    const handleThumbsUp = (messageIndex) => {
      // console.log("Thumbs up for message:", messageIndex);
      // Handle welcome message specially
      const message = messageIndex === "welcome" ? { messageId: welcomeMessageId } : chatMessages[messageIndex];

      // Check if already rated up
      const isAlreadyUp = feedbackState[messageIndex] === "up";

      if (isAlreadyUp) {
        // Remove the rating
        setFeedbackState((prev) => ({
          ...prev,
          [messageIndex]: null,
        }));
      } else {
        // Open modal for feedback
        setFeedbackModalData({
          messageIndex: messageIndex,
          rating: 1,
          comments: "",
        });
        setFeedbackError("");
        setFeedbackModalOpen(true);
      }
    };

    const handleThumbsDown = (messageIndex) => {
      // console.log("Thumbs down for message:", messageIndex);
      // Handle welcome message specially
      const message = messageIndex === "welcome" ? { messageId: welcomeMessageId } : chatMessages[messageIndex];

      // Check if already rated down
      const isAlreadyDown = feedbackState[messageIndex] === "down";

      if (isAlreadyDown) {
        // Remove the rating
        setFeedbackState((prev) => ({
          ...prev,
          [messageIndex]: null,
        }));
      } else {
        // Open modal for feedback
        setFeedbackModalData({
          messageIndex: messageIndex,
          rating: -1,
          comments: "",
        });
        setFeedbackError("");
        setFeedbackModalOpen(true);
      }
    };

    const handleFeedbackSubmit = async () => {
      const { messageIndex, rating, comments } = feedbackModalData;
      // Handle welcome message specially
      const message = messageIndex === "welcome" ? { messageId: welcomeMessageId } : chatMessages[messageIndex];

      // Validate comments - require for both positive and negative feedback
      if (!comments.trim()) {
        if (rating === -1) {
          setFeedbackError(t("feedbackCommentRequired") || "Please provide a comment to help us improve.");
        } else {
          setFeedbackError(t("feedbackCommentRequired") || "Please provide a comment.");
        }
        return;
      }

      // Clear any previous errors
      setFeedbackError("");

      // If message has an ID, call the API
      if (message?.messageId) {
        try {
          const response = await apiService.submitFeedback(
            message.messageId,
            rating,
            comments
          );
          if (response.success) {
            // console.log("Feedback submitted successfully");

            // Show success toast
            toast({
              title: t("feedbackSuccessTitle") || "Thank you for your feedback!",
              description: t("feedbackSuccessDesc") || "Your feedback helps us improve our service.",
              variant: "success",
            });

            // Close modal and reset data
            setFeedbackModalOpen(false);
            setFeedbackModalData({
              messageIndex: null,
              rating: null,
              comments: "",
            });
          } else {
            // Show error toast but don't close modal
            toast({
              title: t("feedbackErrorTitle") || "Error",
              description: t("feedbackErrorDesc") || "Failed to submit feedback. Please try again.",
              variant: "destructive",
            });
          }
        } catch (error) {
          console.error("Error submitting feedback:", error);
          // Show error toast but don't close modal
          toast({
            title: t("feedbackErrorTitle") || "Error",
            description: t("feedbackErrorDesc") || "Failed to submit feedback. Please try again.",
            variant: "destructive",
          });
        }
      }
    };

    const handleFeedbackCancel = () => {
      setFeedbackModalOpen(false);
      setFeedbackError("");
      setFeedbackModalData({
        messageIndex: null,
        rating: null,
        comments: "",
      });
    };

    return (
      <>
        <style>{`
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
          .chat-scroll-container::-webkit-scrollbar-button {
            display: none;
            width: 0;
            height: 0;
          }
          .chat-scroll-container::-webkit-scrollbar-button:start:decrement {
            display: none;
          }
          .chat-scroll-container::-webkit-scrollbar-button:end:increment {
            display: none;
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
            font-weight: 500;
          }
          .message-html-content a:hover {
            color: #1d4ed8;
            text-decoration: none;
          }
          .message-html-content a:visited {
            color: #3b82f6;
          }
          /* Handle nested paragraphs */
          .message-html-content p p {
            margin: 0.25em 0;
          }
          /* Style lists if they exist in the HTML */
          .message-html-content ul,
          .message-html-content ol {
            margin: 0.75em 0;
            padding-left: 1.5em;
          }
          .message-html-content li {
            margin: 0.5em 0;
            line-height: 1.6;
          }
          .message-html-content ol {
            list-style-type: decimal;
          }
          .message-html-content ul {
            list-style-type: disc;
          }
          .message-html-content li strong {
            font-weight: 600;
          }
          /* Nested lists */
          .message-html-content li > ul,
          .message-html-content li > ol {
            margin: 0.5em 0;
            padding-left: 1.5em;
          }
          .message-html-content li > ul {
            list-style-type: circle;
          }
          .message-html-content li > ol {
            list-style-type: lower-alpha;
          }
          /* Style headers */
          .message-html-content h1,
          .message-html-content h2,
          .message-html-content h3,
          .message-html-content h4,
          .message-html-content h5,
          .message-html-content h6 {
            font-weight: 700;
            color: #1f2937;
            line-height: 1.3;
          }
          .message-html-content h1 {
            font-size: 1.5em;
            margin-top: 1em;
            margin-bottom: 0.5em;
          }
          .message-html-content h2 {
            font-size: 1.3em;
            margin-top: 0.8em;
            margin-bottom: 0.4em;
          }
          .message-html-content h3 {
            font-size: 1.2em;
            margin-top: 0.7em;
            margin-bottom: 0.4em;
          }
          .message-html-content h4 {
            font-size: 1.1em;
            margin-top: 0.6em;
            margin-bottom: 0.3em;
          }
          .message-html-content h5,
          .message-html-content h6 {
            font-size: 1em;
            margin-top: 0.5em;
            margin-bottom: 0.3em;
          }
          .message-html-content h1:first-child,
          .message-html-content h2:first-child,
          .message-html-content h3:first-child,
          .message-html-content h4:first-child,
          .message-html-content h5:first-child,
          .message-html-content h6:first-child {
            margin-top: 0;
          }
        `}</style>
        <div
          className={`transition-all duration-300 ease-in-out ${
            isExpanded
              ? "absolute left-6 right-6 bottom-6 flex flex-col max-h-[calc(100vh-6rem)]"
              : "absolute left-6 right-6 bottom-6"
          }`}
        >
          {/* Chat Messages Section - Only visible when expanded */}
          {isExpanded && (
            <div
              ref={chatContainerRef}
              className="mb-6 flex-1 overflow-y-scroll min-h-0 pr-1 chat-scroll-container"
              style={{
                scrollBehavior: "smooth",
                maxHeight: "calc(100vh - 170px)",
                overflowY: "auto",
                padding: "50px 10px",
              }}
            >
              {/* Initial Assistant Welcome Message - Shows API response */}
              {(welcomeMessage || (isExpanded && chatMessages.length === 0 && !isLoadingSession)) && (
                <div className="flex items-center mb-4">
                  <div className="bg-[#F4F4F4] rounded-xl shadow-lg p-6">
                    <div className="flex items-start space-x-3">
                      <div className="flex-1">
                        <p style={{overflowWrap: "anywhere"}} 
                          className="text-gray-800 text-sm leading-relaxed">
                          {welcomeMessage || (
                            <div className="flex justify-center">
                              <div className="w-3 h-3 bg-gray-400 rounded-full animate-pulse"></div>
                            </div>
                          )}
                        </p>
                      </div>
                    </div>
                  </div>
                  {/* Only show feedback buttons when welcomeMessage exists and not in any loading state */}
                  {welcomeMessage && !isLoadingSubcategories && !isLoadingQuestions && !isLoadingAnswer && !isLoadingUserQuery && (
                    <div className="flex space-x-1">
                    <button
                      className="p-1 rounded transition-colors"
                      onClick={() => handleThumbsUp("welcome")}
                    >
                      <ThumbsUp
                        className={`w-4 h-4 transition-colors ${
                          feedbackState["welcome"] === "up"
                            ? "text-green-500"
                            : "text-gray-400 hover:text-green-500"
                        }`}
                      />
                    </button>
                    <button
                      className="p-1 rounded transition-colors"
                      onClick={() => handleThumbsDown("welcome")}
                    >
                      <ThumbsDown
                        className={`w-4 h-4 transition-colors ${
                          feedbackState["welcome"] === "down"
                            ? "text-red-500"
                            : "text-gray-400 hover:text-red-500"
                        }`}
                      />
                    </button>
                  </div>
                  )}
                </div>
              )}

              {/* Quick Action Buttons - Show categories from API below the welcome message */}
              {categories.length > 0 && (
                <div className="flex flex-wrap gap-2 mb-4">
                  {categories.map((category, index) => {
                    const categoryLabel = typeof category === 'string' ? category : category.label;
                    const isSelected = selectedCategory === categoryLabel;
                    return (
                      <button
                        key={index}
                        onClick={() => handleButtonClick(categoryLabel, "category")}
                        disabled={isLoadingSubcategories || isCategoryDisabled}
                        style={{
                          backgroundColor: isCategoryDisabled
                            ? isSelected
                              ? "#014554"
                              : "#e5e7eb"
                            : isSelected
                            ? "#014554"
                            : "#014554",
                          color: isCategoryDisabled
                            ? isSelected
                              ? "white"
                              : "#6b7280"
                            : isSelected
                            ? "white"
                            : "#FFFFFF",
                        }}
                        className={`px-3 py-2 rounded-[16px] text-sm transition-colors flex items-center gap-2 ${
                          isCategoryDisabled
                            ? "cursor-not-allowed"
                            : "hover:opacity-90"
                        } ${
                          isLoadingSubcategories
                            ? "opacity-50 cursor-not-allowed"
                            : ""
                        }`}
                      >
                        {categoryLabel}
                      </button>
                    );
                  })}
                </div>
              )}

              {/* Chat Messages */}
              {chatMessages.map((msg, index) => (
                <div key={index} className="mb-4 w-full">
                  {msg.type === "assistant" ? (
                    <div>
                      {/* Only show message container if there's content */}
                      {msg.content && msg.content.trim() && (
                        <div className="flex items-center space-x-2">
                          <div className="bg-[#F4F4F4] rounded-[8px] shadow-lg p-6 max-w-[80%]">
                            <div className="flex items-start space-x-3">
                              <div className="flex-1">
                                {/* Conditionally render HTML or plain text */}
                                {msg.isHtml ? (
                                  <div
                                    style={{ overflowWrap: "anywhere", whiteSpace: "pre-wrap" }}
                                    className="text-gray-800 text-sm leading-relaxed message-html-content"
                                    dangerouslySetInnerHTML={{
                                      __html: msg.content,
                                    }}
                                  />
                                ) : (
                                  <p 
                                  style={{overflowWrap: "anywhere" }}
                                  className="text-gray-800 text-sm leading-relaxed">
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
                              <ThumbsUp
                                className={`w-4 h-4 transition-colors ${
                                  feedbackState[index] === "up"
                                    ? "text-green-500"
                                    : "text-gray-400 hover:text-green-500"
                                }`}
                              />
                            </button>
                            <button
                              className="p-1 rounded transition-colors"
                              onClick={() => handleThumbsDown(index)}
                            >
                              <ThumbsDown
                                className={`w-4 h-4 transition-colors ${
                                  feedbackState[index] === "down"
                                    ? "text-red-500"
                                    : "text-gray-400 hover:text-red-500"
                                }`}
                              />
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="w-full flex justify-end">
                      <div className="bg-[#014554] text-white rounded-[8px] px-4 py-3 max-w-xs shadow-md">
                        <p className="text-sm" style={{ color: "white", overflowWrap: "break-word" }}>
                          {msg.content}
                        </p>
                      </div>
                    </div>
                  )}

                  {/* Show subcategory buttons after the message that introduced them */}
                  {msg.type === "assistant" &&
                    msg.showSubcategories &&
                    subcategories.length > 0 &&
                    selectedCategory &&
                    !isLoadingSubcategories && (
                      <div className="flex flex-wrap gap-2 mt-4 mb-4">
                        {subcategories.map((subcategory, subIndex) => {
                          const subcategoryLabel = typeof subcategory === 'string' ? subcategory : subcategory.label;
                          const isSelected =
                            selectedSubcategory === subcategoryLabel;
                          return (
                            <button
                              key={subIndex}
                              onClick={() =>
                                handleButtonClick(subcategoryLabel, "subcategory")
                              }
                              disabled={
                                isLoadingQuestions || isSubcategoryDisabled
                              }
                              style={{
                                backgroundColor: isSubcategoryDisabled
                                  ? isSelected
                                    ? "#014554"
                                    : "#e5e7eb"
                                  : isSelected
                                  ? "#014554"
                                  : "#014554",
                                color: isSubcategoryDisabled
                                  ? isSelected
                                    ? "white"
                                    : "#6b7280"
                                  : isSelected
                                  ? "white"
                                  : "#FFFFFF",
                              }}
                              className={`px-3 py-2 rounded-[16px] text-sm transition-colors flex items-center gap-2 ${
                                isSubcategoryDisabled
                                  ? "cursor-not-allowed"
                                  : "hover:opacity-90"
                              } ${
                                isLoadingQuestions
                                  ? "opacity-50 cursor-not-allowed"
                                  : ""
                              }`}
                            >
                              {subcategoryLabel}
                            </button>
                          );
                        })}
                      </div>
                    )}

                  {/* Show question list after the message that introduced them */}
                  {msg.type === "assistant" &&
                    msg.showQuestions &&
                    questions.length > 0 &&
                    selectedSubcategory &&
                    !isLoadingQuestions && (
                      <div className="mt-4 mb-4 flex">
                        <div className="bg-[#F4F4F4] rounded-lg p-4">
                          <h4 className="text-sm font-medium text-gray-700 mb-3">
                            {t("questionBest")}
                          </h4>
                          <ol className="space-y-2">
                            {questions.map((question, questionIndex) => {
                              const questionLabel = typeof question === 'string' ? question : question.label;
                              const isClicked =
                                clickedQuestions.includes(questionLabel);
                              const isSelected = selectedQuestion === questionLabel;
                              return (
                                <li key={questionIndex}>
                                  <button
                                    onClick={() =>
                                      handleButtonClick(questionLabel, "question")
                                    }
                                    disabled={isLoadingAnswer || isClicked}
                                    style={{
                                      backgroundColor: isClicked
                                        ? "#e5e7eb"
                                        : isSelected
                                        ? "#014554"
                                        : "transparent",
                                      color: isClicked ? "#6b7280" : "#000000",
                                    }}
                                    className={`w-full text-left px-3 py-2 rounded-md text-sm transition-colors flex items-start justify-between group ${
                                      isClicked
                                        ? "cursor-not-allowed"
                                        : "hover:bg-white hover:shadow-sm"
                                    } ${
                                      isLoadingAnswer
                                        ? "opacity-50 cursor-not-allowed"
                                        : ""
                                    }`}
                                  >
                                    <span className="flex items-start">
                                      <span className="text-gray-400 mr-2 flex-shrink-0 mt-0.5">
                                        {questionIndex + 1}.
                                      </span>
                                      <span className="leading-relaxed">
                                        {questionLabel}
                                      </span>
                                    </span>
                                    <div className="flex items-center space-x-1">
                                      {isLoadingAnswer &&
                                        selectedQuestion === questionLabel && (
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
                              );
                            })}
                          </ol>
                        </div>
                        {/* Feedback buttons on the side of the message box */}
                          <div className="flex space-x-1 pt-2">
                            <button
                              className="p-1 rounded transition-colors"
                              onClick={() => handleThumbsUp(index)}
                            >
                              <ThumbsUp
                                className={`w-4 h-4 transition-colors ${
                                  feedbackState[index] === "up"
                                    ? "text-green-500"
                                    : "text-gray-400 hover:text-green-500"
                                }`}
                              />
                            </button>
                            <button
                              className="p-1 rounded transition-colors"
                              onClick={() => handleThumbsDown(index)}
                            >
                              <ThumbsDown
                                className={`w-4 h-4 transition-colors ${
                                  feedbackState[index] === "down"
                                    ? "text-red-500"
                                    : "text-gray-400 hover:text-red-500"
                                }`}
                              />
                            </button>
                          </div>
                      </div>
                    )}
                </div>
              ))}

              {/* Loading indicator for any API call */}
              {(isLoadingUserQuery || isLoadingSubcategories || isLoadingQuestions || isLoadingAnswer || isLoadingSession) && (
                <div className="flex items-center mb-4">
                  <div className="bg-[#F4F4F4] rounded-xl shadow-lg p-6">
                    <div className="flex justify-center">
                      <div className="w-3 h-3 bg-gray-400 rounded-full animate-pulse"></div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Input Section */}
          <div className={`relative ${isExpanded ? "flex-shrink-0" : ""}`}>
            {/* Suggestions Dropdown - Now positioned ABOVE the input */}
            {isExpanded && showSuggestions && (
              <div
                ref={suggestionsRef}
                className="absolute z-50 w-full bg-white border border-gray-200 rounded-lg shadow-lg max-h-60 overflow-y-auto"
                style={{
                  bottom: "72px", // Position above the input
                  left: 0,
                }}
              >
                {isLoadingSuggestions ? (
                  <div className="flex items-center justify-center p-3">
                    <Loader2 className="w-4 h-4 animate-spin text-gray-400 mr-2" />
                    <span className="text-sm text-gray-500">
                      {t("loadingSuggestions")}
                    </span>
                  </div>
                ) : suggestions.length > 0 ? (
                  <ul className="py-1">
                    {suggestions.map((suggestion, index) => (
                      <li key={index}>
                        <button
                          onClick={() => handleSuggestionClick(suggestion)}
                          className={`w-full text-left px-4 py-3 text-sm hover:bg-gray-50 focus:bg-gray-50 focus:outline-none transition-colors ${
                            index === selectedSuggestionIndex
                              ? "bg-blue-50 text-blue-700"
                              : "text-gray-700"
                          }`}
                          onMouseEnter={() => setSelectedSuggestionIndex(index)}
                          onMouseLeave={() => setSelectedSuggestionIndex(-1)}
                        >
                          <div className="flex items-start">
                            <img
                              src={Sparkle}
                              alt="Sparkle"
                              className="w-4 h-4 mr-2 flex-shrink-0 mt-0.5"
                            />
                            <span className="leading-relaxed">
                              {suggestion}
                            </span>
                          </div>
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </div>
            )}

            <Input
              ref={inputRef}
              value={message}
              onChange={handleInputChange}
              onKeyDown={handleKeyPress}
              onClick={handleClick}
              placeholder={t("askHRBot")}
              style={{
                background: isExpanded ? "white" : "#F6F6F6",
                boxShadow: "0px 0px 2px 0px #00000040",
              }}
              className={`pr-24 border-gray-200 rounded-[38px] text-base placeholder:text-gray-500 focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all duration-300 h-16 w-full`}
              disabled={isLoadingUserQuery}
              autoComplete="off"
            />

            {/* Microphone Button - Always show with larger input */}
            <Button
              onClick={handleMicToggle}
              size="icon"
              type="button"
              style={{ background: "none", color: isListening ? "#ef4444" : "#656565" }}
              className="absolute right-14 top-3 w-10 h-10 rounded-lg transition-all duration-300"
              disabled={isLoadingUserQuery || !isExpanded}
              title={isListening ? t("stopListening") || "Stop listening" : t("startListening") || "Start voice input"}
            >
              <Mic className={`w-5 h-5 ${isListening ? "animate-pulse" : ""}`} />
            </Button>

            {/* Send Button */}
            <Button
              onClick={() => handleSubmit()}
              size="icon"
              style={{ background: "none", color: "#656565" }}
              className="absolute right-3 top-3 w-10 h-10 text-white rounded-lg transition-all duration-300"
              disabled={!message.trim() || isLoadingUserQuery}
            >
              <img
                src={SendButton}
                alt="Send"
                className="w-5 h-5"
              />
            </Button>
          </div>
        </div>

        {/* Feedback Modal */}
        <Dialog open={feedbackModalOpen} onOpenChange={setFeedbackModalOpen}>
          <DialogContent className="sm:max-w-[500px]">
            <DialogHeader>
              <DialogTitle>
                {feedbackModalData.rating === 1
                  ? t("feedbackPositiveTitle") || "Share your feedback"
                  : t("feedbackNegativeTitle") || "Help us improve"}
              </DialogTitle>
              <DialogDescription>
                {feedbackModalData.rating === 1
                  ? t("feedbackPositiveDesc") || "We're glad you found this helpful! Would you like to add any comments?"
                  : t("feedbackNegativeDesc") || "We're sorry this wasn't helpful. Please let us know how we can improve."}
              </DialogDescription>
            </DialogHeader>
            <div className="grid gap-4 py-4">
              <div className="grid gap-2">
                <label htmlFor="comments" className="text-sm font-medium">
                  {t("feedbackCommentsLabel")}
                  <span className="text-red-500 ml-1">*</span>
                </label>
                <Textarea
                  id="comments"
                  placeholder={t("feedbackCommentsPlaceholder") || "Share your thoughts..."}
                  value={feedbackModalData.comments}
                  onChange={(e) => {
                    setFeedbackModalData((prev) => ({
                      ...prev,
                      comments: e.target.value,
                    }));
                    // Clear error when user starts typing
                    if (feedbackError) {
                      setFeedbackError("");
                    }
                  }}
                  className={`min-h-[100px] border-gray-300 ${
                    feedbackError ? "border-red-500 focus:ring-red-500" : ""
                  }`}
                />
                {feedbackError && (
                  <p className="text-sm text-red-500 mt-1">{feedbackError}</p>
                )}
              </div>
            </div>
            <DialogFooter>
              <Button
                className="border-gray-300"
                type="button"
                variant="outline"
                onClick={handleFeedbackCancel}
              >
                {t("cancel") || "Cancel"}
              </Button>
              <Button
                type="button"
                onClick={handleFeedbackSubmit}
                style={{ backgroundColor: "#014554", color: "white" }}
              >
                {t("submit")}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </>
    );
  }
);

ChatInterface.displayName = "ChatInterface";

export default ChatInterface;
