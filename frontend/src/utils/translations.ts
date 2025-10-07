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
    recents: "Chats",
    clearHistory: "Clear History",
    clearHistoryConfirm: "Are you sure you want to clear all chat history?",
    delete: "Delete",
    deleteChat: "Delete Chat",
    deleteChatConfirm: "Are you sure you want to delete this chat? This action cannot be undone.",
    chatDeleted: "Chat Deleted",
    chatDeletedSuccess: "The chat has been successfully deleted.",
    cancel: "Cancel",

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

    // Language buttons
    japanese: "Japanese",
    english: "English",

    // User profile
    adminName: "Admin",
    adminEmail: "Admin@daimlertruck.com",

    // Fallback messages
    fallbackWelcome: "Welcome! I'm ready to help with your HR queries.",

    // Categories
    leaveRequest: "Leave Request",
    payslip: "Payslip",
    benefits: "Benefits",
    policies: "Policies",

    // Welcome message variations
    simplifyingWork: "Simplifying Work,",
    oneQuery: "One Query at a Time",
    oneStopAssistant: "Your one-stop assistant for all HR queries – salary, leave, benefits, and more.",

    //Feedback
    feedbackPositiveTitle : "Share your feedback",
    feedbackNegativeTitle : "Help us improve",
    feedbackPositiveDesc : "We're glad you found this helpful! Would you like to add any comments?",
    feedbackNegativeDesc : "We're sorry this wasn't helpful. Please let us know how we can improve.",
    feedbackCommentsLabel : "Feel free to leave a comment.",
    feedbackCommentsPlaceholder : "Share your thoughts...",
    submit : "Submit",
    feedbackSuccessTitle : "Thank you for your feedback!",
    feedbackSuccessDesc : "Your feedback helps us improve our service.",
    feedbackCommentRequired : "Please provide a comment to help us improve.",

    //Sidebar
    today : "Today",
    yesterday : "Yesterday",
    past7Days : "Past 7 Days",
    past30Days : "Past 30 Days",
    older : "Older",
    loading : "Loading..."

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
    recents: "チャット",
    clearHistory: "履歴をクリア",
    clearHistoryConfirm: "すべてのチャット履歴をクリアしてもよろしいですか？",
    delete: "削除",
    deleteChat: "チャットを削除",
    deleteChatConfirm: "このチャットを削除してもよろしいですか？この操作は元に戻せません。",
    chatDeleted: "チャットが削除されました",
    chatDeletedSuccess: "チャットが正常に削除されました。",
    cancel: "キャンセル",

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

    // Language buttons
    japanese: "日本語",
    english: "English",

    // User profile
    adminName: "管理者",
    adminEmail: "Admin@daimlertruck.com",

    // Fallback messages
    fallbackWelcome: "ようこそ！HRクエリのお手伝いをいたします。",

    // Categories
    leaveRequest: "休暇申請",
    payslip: "給与明細",
    benefits: "福利厚生",
    policies: "ポリシー",

    // Welcome message variations
    simplifyingWork: "仕事を簡素化し、",
    oneQuery: "一度に一つのクエリ",
    oneStopAssistant: "給与、休暇、福利厚生など、すべてのHRクエリのワンストップアシスタント。",

    // Feedback
    feedbackPositiveTitle : "フィードバックを共有する",
    feedbackNegativeTitle : "改善にご協力ください",
    feedbackPositiveDesc : "お役に立ててうれしいです！何かコメントを追加しますか？",
    feedbackNegativeDesc : "お役に立てず申し訳ありません。改善のためにご意見をお聞かせください。",
    feedbackCommentsLabel : "お気軽にコメントをお寄せください。",
    feedbackCommentsPlaceholder : "ご意見をお聞かせください…",
    submit : "送信",
    feedbackSuccessTitle : "フィードバックをありがとうございます！",
    feedbackSuccessDesc : "皆さまのフィードバックは、サービスの向上に役立ちます。",
    feedbackCommentRequired : "改善のために、コメントをご記入ください。",

     //Sidebar
    today : "今日",
    yesterday : "昨日",
    past7Days : "過去7日間",
    past30Days : "過去30日間",
    older : "以前",
    loading : "読み込み中..."


  }
};

export const useTranslation = (language: string) => {
  const currentLanguage = language === "Japanese" ? "Japanese" : "English";
  return {
    t: (key: string) => {
      const translation = translations[currentLanguage]?.[key] || translations.English[key] || key;
      // Debug logging (remove in production)
      // console.log(`Translation for "${key}" in ${currentLanguage}: "${translation}"`);
      return translation;
    },
    language: currentLanguage
  };
};