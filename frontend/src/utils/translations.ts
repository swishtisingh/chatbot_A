export const translations = {
  English: {
    // Welcome Screen
    welcomeTitle: "Welcome to HR Connect",
    welcomeSubtitle: "Your personal HR assistant for leave requests, payslips, and more.",

    // Chat Interface
    askHRBot: "Ask HR Bot",
    processingQuestion: "Processing your question...",
    questionBest: "Please select the question that best answers your concern",

    // Sidebar
    newChat: "New chat",
    recents: "Recents",

    // Header
    logout: "Logout",

    // Login Page
    loginTitle: "Welcome to HR Connect",
    loginSubtitle: "Please sign in to access your HR assistant",
    loginButton: "Login Via Microsoft Account",
    secureAuth: "Secure authentication powered by Microsoft",
    termsText: "By signing in, you agree to our terms of service and privacy policy",

    // Other UI elements
    thumbsUp: "Thumbs up",
    thumbsDown: "Thumbs down",
    loadingSuggestions: "Loading suggestions...",

    // Welcome message variations
    simplifyingWork: "Simplifying Work,",
    oneQuery: "One Query at a Time",
    oneStopAssistant: "Your one-stop assistant for all HR queries – salary, leave, benefits, and more.",
  },

  Japanese: {
    // Welcome Screen
    welcomeTitle: "HR Connectへようこそ",
    welcomeSubtitle: "休暇申請、給与明細などのための個人HRアシスタント。",

    // Chat Interface
    askHRBot: "HRボットに質問する",
    processingQuestion: "質問を処理中...",
    questionBest: "あなたの懸念に最も適した質問を選択してください",

    // Sidebar
    newChat: "新しいチャット",
    recents: "最近の履歴",

    // Header
    logout: "ログアウト",

    // Login Page
    loginTitle: "HR Connectへようこそ",
    loginSubtitle: "HRアシスタントにアクセスするにはサインインしてください",
    loginButton: "Microsoftアカウントでログイン",
    secureAuth: "Microsoftによる安全な認証",
    termsText: "サインインすることで、利用規約とプライバシーポリシーに同意したものとみなします",

    // Other UI elements
    thumbsUp: "いいね",
    thumbsDown: "よくない",
    loadingSuggestions: "候補を読み込み中...",

    // Welcome message variations
    simplifyingWork: "仕事を簡素化し、",
    oneQuery: "一度に一つのクエリ",
    oneStopAssistant: "給与、休暇、福利厚生など、すべてのHRクエリのワンストップアシスタント。",
  }
};

export const useTranslation = (language: string) => {
  const currentLanguage = language === "Japanese" ? "Japanese" : "English";
  return {
    t: (key: string) => {
      return translations[currentLanguage][key] || translations.English[key] || key;
    },
    language: currentLanguage
  };
};