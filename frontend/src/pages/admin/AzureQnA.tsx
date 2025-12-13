import React, { useEffect, useState, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { FiSearch } from "react-icons/fi";
import { Pencil, Trash2, Plus } from "lucide-react";
import DataTable from "./components/DataTable";
import Loader from "./components/Loader";
import Snackbar from "./components/Snackbar";
import QnAEditModal from "./components/QnAEditModal";
import { getQnAs, updateQnA, deleteQnA, addQnA, QnAPair } from "../../services/adminDashboardService";
import { useTranslation } from "@/utils/translations";
import { getAdminEmail } from "@/utils/sessionStorage";
import { useAdminLanguage } from "../../contexts/AdminLanguageContext";
import { decodeHtml64 } from "@/utils/html64Decoder";

const AzureQnA: React.FC = () => {
  const { selectedLanguage } = useAdminLanguage();
  const { t } = useTranslation(selectedLanguage);
  const navigate = useNavigate();
  
  // Check user role - only super_admin can access QNA Management
  const userRole = sessionStorage.getItem('userRole');
  
  useEffect(() => {
    if (userRole !== 'super_admin') {
      console.log('AzureQnA - Access denied, redirecting to dashboard');
      navigate('/admin/dashboard', { replace: true });
    }
  }, [userRole, navigate]);
  
  // Don't render content if user is not super_admin
  if (userRole !== 'super_admin') {
    return null;
  }
  const [qnas, setQnas] = useState<QnAPair[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [snackbar, setSnackbar] = useState<{ open: boolean; message: string; variant?: "success" | "error" | "info" }>({ open: false, message: "" });
  const [searchQuery, setSearchQuery] = useState("");
  const [editingQnA, setEditingQnA] = useState<QnAPair | null>(null);
  const [isEditModalOpen, setIsEditModalOpen] = useState(false);
  const [deleteConfirmId, setDeleteConfirmId] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [totalCount, setTotalCount] = useState(0);
  const pageSize = 100;
  const isManualUpdateRef = useRef(false); // Track if we're doing a manual update

  const adminEmail = getAdminEmail();
  const language = selectedLanguage === "Japanese" ? "ja" : "en";

  // Helper function to parse and format error messages
  const parseErrorMessage = (error: any, defaultMessage: string = t("invalidInput")): string => {
    if (!error) return defaultMessage;
    
    const errorMessage = error.message || error.toString() || "";
    
    // Check for network errors first
    const errorLower = errorMessage.toLowerCase();
    if (errorMessage === "NETWORK_ERROR" || 
        errorLower.includes("network") || 
        errorLower.includes("connection") ||
        errorLower.includes("failed to resolve") ||
        errorLower.includes("getaddrinfo failed") ||
        errorLower.includes("name resolution") ||
        errorLower.includes("httpsconnectionpool") ||
        errorLower.includes("max retries exceeded") ||
        errorLower.includes("urllib3.connection")) {
      return t("networkError");
    }
    
    // Check for common validation errors and provide user-friendly messages
    if (errorMessage.toLowerCase().includes("questions") && 
        (errorMessage.toLowerCase().includes("should not be") || 
         errorMessage.toLowerCase().includes("required") ||
         errorMessage.toLowerCase().includes("empty"))) {
      return t("questionsRequired");
    }
    if (errorMessage.toLowerCase().includes("answer") && 
        (errorMessage.toLowerCase().includes("should not be") || 
         errorMessage.toLowerCase().includes("required") ||
         errorMessage.toLowerCase().includes("empty"))) {
      return t("answerRequired");
    }
    if (errorMessage.includes("ValidationFailure") || errorMessage.includes("InvalidArgument")) {
      return t("validationError");
    }
    
    // If error message is too technical or contains status codes, show a generic message
    if (errorMessage.includes("400") || errorMessage.includes("Invalid input") || 
        errorMessage.includes("Details:") || errorMessage.includes("error")) {
      return t("invalidInput");
    }
    
    // Return the error message if it's user-friendly (short and readable), otherwise return generic message
    return errorMessage.length > 100 || errorMessage.includes("{") ? t("invalidInput") : errorMessage;
  };

  // Fetch QnAs when language or page changes
  useEffect(() => {
    // Skip automatic fetch if we're in the middle of a manual update
    if (isManualUpdateRef.current) {
      isManualUpdateRef.current = false; // Reset the flag
      return;
    }
    fetchQnAs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [language, page]);

  // Debounced search effect - resets to page 1 and fetches
  useEffect(() => {
    const timer = setTimeout(() => {
      setPage(1);
      fetchQnAs();
    }, 500); // 500ms debounce

    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchQuery]);

  const fetchQnAs = async (cacheBust: boolean = false) => {
    setLoading(true);
    setError(null);
    try {
      const skip = (page - 1) * pageSize;
      const response = await getQnAs({
        language,
        top: pageSize,
        skip,
        search: searchQuery.trim() || undefined,
        adminEmail,
        cacheBust, // Pass cache-busting flag
      });
      setQnas(response.value || []);
      // Use totalCount from backend, which represents total records (not just current page)
      setTotalCount(response.totalCount || 0);
    } catch (err: any) {
      // Use parseErrorMessage to get user-friendly error message
      const errorMessage = parseErrorMessage(err, t("failedToLoadQnaPairs"));
      setError(errorMessage);
      setSnackbar({ open: true, message: errorMessage, variant: "error" });
    } finally {
      setLoading(false);
    }
  };

  const handleAdd = () => {
    setEditingQnA(null);
    setIsEditModalOpen(true);
  };

  const handleEdit = (qna: QnAPair) => {
    setEditingQnA(qna);
    setIsEditModalOpen(true);
  };

  const handleSaveEdit = async (questions: string[], answer: string) => {
    if (!editingQnA) {
      // Add mode
      setLoading(true);
      try {
        await addQnA({
          language,
          questions,
          answer,
          adminEmail,
        });
        setSnackbar({ open: true, message: t("qnaAddedSuccessfully"), variant: "success" });
        setIsEditModalOpen(false);
        setEditingQnA(null);
        // Wait a bit for Azure to process the add, then refetch with cache-busting
        // This prevents race conditions where Azure hasn't finished processing yet
        setTimeout(async () => {
          // Set flag to prevent useEffect from interfering
          isManualUpdateRef.current = true;
          // Reset to first page after add
          setPage(1);
          await fetchQnAs(true); // Use cache-busting
        }, 1000); // Increased delay for dev environment
      } catch (err: any) {
        const errorMessage = parseErrorMessage(err, t("failedToAddQna"));
        setSnackbar({ open: true, message: errorMessage, variant: "error" });
      } finally {
        setLoading(false);
      }
      return;
    }

    // Edit mode
    setLoading(true);
    const originalQnaId = editingQnA.id;
    const currentPageBeforeUpdate = page; // Store current page to preserve context
    try {
      await updateQnA({
        qnaId: editingQnA.id,
        language,
        questions,
        answer,
        adminEmail,
      });
      setSnackbar({ open: true, message: t("qnaUpdatedSuccessfully"), variant: "success" });
      setIsEditModalOpen(false);
      setEditingQnA(null);
      
      // Wait for Azure to process, then refresh current page with cache-busting
      // This preserves the user's current view instead of resetting to page 1
      const refreshCurrentPage = async (attempt: number = 1, maxAttempts: number = 3) => {
        // Wait progressively longer on each retry (1500ms, 2000ms, 2500ms)
        const delay = 1500 * attempt;
        await new Promise(resolve => setTimeout(resolve, delay));
        
        // Set flag to prevent useEffect from interfering
        isManualUpdateRef.current = true;
        
        // Keep the current page instead of resetting to page 1
        // This ensures the user sees the updated item in context
        await fetchQnAs(true); // Use cache-busting to get fresh data
        
        // Verify the updated item exists in the current view
        const currentResponse = await getQnAs({
          language,
          top: pageSize,
          skip: (page - 1) * pageSize,
          search: searchQuery.trim() || undefined,
          adminEmail,
          cacheBust: true,
        });
        
        const itemFound = currentResponse.value?.some(qna => qna.id === originalQnaId);
        
        if (!itemFound && attempt < maxAttempts) {
          // Item might be on a different page due to sorting, try to find it
          const allDataResponse = await getQnAs({
            language,
            top: 10000,
            skip: 0,
            search: searchQuery.trim() || undefined,
            adminEmail,
            cacheBust: true,
          });
          
          const allQnas = allDataResponse.value || [];
          const itemIndex = allQnas.findIndex(qna => qna.id === originalQnaId);
          
          if (itemIndex !== -1) {
            // Found the item, navigate to its page
            const targetPage = Math.floor(itemIndex / pageSize) + 1;
            isManualUpdateRef.current = true; // Prevent useEffect from interfering
            setPage(targetPage);
            await fetchQnAs(true);
          } else {
            // Item not found yet, retry
            console.log(`[QnA Update] Item ${originalQnaId} not found, retrying (attempt ${attempt + 1}/${maxAttempts})`);
            await refreshCurrentPage(attempt + 1, maxAttempts);
          }
        } else if (!itemFound) {
          // Max attempts reached, stay on current page
          console.warn(`[QnA Update] Item ${originalQnaId} not found after ${maxAttempts} attempts, staying on current page`);
        }
      };
      
      await refreshCurrentPage();
    } catch (err: any) {
      const errorMessage = parseErrorMessage(err, t("failedToUpdateQna"));
      setSnackbar({ open: true, message: errorMessage, variant: "error" });
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (qnaId: string) => {
    setLoading(true);
    try {
      // Optimistically remove the item from the list immediately
      setQnas(prevQnas => prevQnas.filter(qna => qna.id !== qnaId));
      setTotalCount(prevCount => Math.max(0, prevCount - 1));
      
      await deleteQnA({
        qnaId,
        language,
        adminEmail,
      });
      setSnackbar({ open: true, message: t("qnaDeletedSuccessfully"), variant: "success" });
      setDeleteConfirmId(null);
      
      // Retry logic: refetch with cache-busting multiple times to ensure deletion is reflected
      // On dev, Azure processes faster but cache might be stale, so we retry with increasing delays
      const retryFetch = async (attempt: number = 1, maxAttempts: number = 3) => {
        // Wait progressively longer on each retry (1000ms, 1500ms, 2000ms)
        const delay = 1000 * attempt;
        await new Promise(resolve => setTimeout(resolve, delay));
        
        // Set flag to prevent useEffect from interfering
        isManualUpdateRef.current = true;
        // Reset to first page after delete
        setPage(1);
        // Use cache-busting to ensure fresh data
        await fetchQnAs(true);
        
        // After fetch, check if item still exists in the response
        // We'll do one more verification fetch
        const verifyResponse = await getQnAs({
          language,
          top: pageSize,
          skip: 0,
          search: searchQuery.trim() || undefined,
          adminEmail,
          cacheBust: true,
        });
        
        const stillExists = verifyResponse.value?.some(qna => qna.id === qnaId);
        
        if (stillExists && attempt < maxAttempts) {
          // Item still exists, retry
          console.log(`[QnA Delete] Item ${qnaId} still exists, retrying (attempt ${attempt + 1}/${maxAttempts})`);
          await retryFetch(attempt + 1, maxAttempts);
        } else if (stillExists) {
          // Max attempts reached, log warning but don't fail
          console.warn(`[QnA Delete] Item ${qnaId} still appears after ${maxAttempts} attempts`);
        }
      };
      
      await retryFetch();
    } catch (err: any) {
      // If delete fails, restore the item by refetching
      const errorMessage = parseErrorMessage(err, t("failedToDeleteQna"));
      setSnackbar({ open: true, message: errorMessage, variant: "error" });
      // Refetch to restore correct state with cache-busting
      await fetchQnAs(true);
    } finally {
      setLoading(false);
    }
  };

  const columns = [
    {
      key: "questions",
      header: t("questions"),
      width: "min-w-[180px] sm:min-w-[220px] md:min-w-[280px]",
      render: (row: QnAPair) => (
        <div className="space-y-1">
          {row.questions.slice(0, 2).map((q, idx) => (
            <div key={idx} className="text-xs sm:text-xs md:text-sm text-gray-800 break-words">
              {q}
            </div>
          ))}
          {row.questions.length > 2 && (
            <div className="text-xs text-gray-500">
              +{row.questions.length - 2} {t("moreQuestions")}
            </div>
          )}
        </div>
      ),
      sortValue: (row: QnAPair) => row.questions[0] || "",
    },
    {
      key: "answer",
      header: t("answer"),
      width: "min-w-[200px] sm:min-w-[280px] md:min-w-[350px]",
      render: (row: QnAPair) => {
        const decodedAnswer = decodeHtml64(row.answer);
        const preview = decodedAnswer.length > 200 
          ? decodedAnswer.substring(0, 200) + "..." 
          : decodedAnswer;
        return (
          <div
            className="text-xs sm:text-xs md:text-sm text-gray-700 line-clamp-3 break-words"
            dangerouslySetInnerHTML={{ __html: preview }}
          />
        );
      },
      sortValue: (row: QnAPair) => decodeHtml64(row.answer),
    },
    // {
    //   key: "source",
    //   header: "Source",
    //   width: "min-w-[150px]",
    //   render: (row: QnAPair) => (
    //     <span className="text-sm text-gray-600">{row.source || "N/A"}</span>
    //   ),
    //   sortValue: (row: QnAPair) => row.source || "",
    // },
    {
      key: "action",
      header: t("actions"),
      width: "min-w-[90px] sm:min-w-[100px] md:min-w-[120px]",
      align: "text-right",
      render: (row: QnAPair) => (
        <div className="flex items-center justify-end gap-1 sm:gap-1.5 md:gap-2">
          <button
            onClick={() => handleEdit(row)}
            className="p-1.5 sm:p-1.5 md:p-2 text-[#083F4B] hover:bg-gray-100 rounded-full transition-colors"
            title={t("edit")}
          >
            <Pencil className="w-3.5 h-3.5 sm:w-3.5 md:w-4 md:h-4" />
          </button>
          <button
            onClick={() => setDeleteConfirmId(row.id)}
            className="p-1.5 sm:p-1.5 md:p-2 text-red-600 hover:bg-red-50 rounded-full transition-colors"
            title={t("delete")}
          >
            <Trash2 className="w-3.5 h-3.5 sm:w-3.5 md:w-4 md:h-4" />
          </button>
        </div>
      ),
      sortValue: () => "",
    },
  ];

  return (
    <div className="p-3 sm:p-4 md:p-6 h-full overflow-y-auto bg-white rounded-lg" style={{ scrollbarWidth: "none" }}>
      <div className="rounded-2xl border border-gray-200 bg-white">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between px-3 sm:px-4 md:px-6 py-4 sm:py-4 md:py-5">
          <h2 className="text-xl sm:text-xl md:text-2xl font-semibold">{t("qnaManagement")}</h2>
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2 sm:gap-3 w-full lg:w-auto">
            <div className="relative w-full sm:flex-1 sm:max-w-[280px] md:max-w-[320px] lg:max-w-[380px]">
              <input
                type="text"
                placeholder={t("search")}
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                }}
                onKeyPress={(e) => {
                  if (e.key === "Enter") {
                    setPage(1);
                    fetchQnAs();
                  }
                }}
                className="pl-3 pr-10 py-2 rounded-full border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-[#1B8EA6] w-full"
              />
              <button
                onClick={() => {
                  setPage(1);
                  fetchQnAs();
                }}
                className="absolute right-1 top-1/2 -translate-y-1/2 p-1.5 rounded-full bg-[#083F4B] text-white hover:opacity-95 flex-shrink-0"
              >
                <FiSearch className="w-4 h-4" />
              </button>
            </div>
            <button
              onClick={handleAdd}
              className="inline-flex items-center justify-center gap-2 rounded-full bg-[#083F4B] text-white px-3 sm:px-4 md:px-5 py-2 sm:py-2 md:py-2.5 text-sm hover:opacity-95 whitespace-nowrap flex-shrink-0 w-full sm:w-auto"
            >
              <Plus className="w-4 h-4 flex-shrink-0" />
              <span className="hidden md:inline">{t("addQnaPair")}</span>
              <span className="md:hidden">{t("add")}</span>
            </button>
          </div>
        </div>

        {error && <div className="px-3 sm:px-6 py-2 text-red-500 text-center text-sm sm:text-base">{error}</div>}
        <Snackbar
          open={snackbar.open}
          message={snackbar.message}
          variant={snackbar.variant}
          onClose={() => setSnackbar({ open: false, message: "" })}
        />

        <div>
          <DataTable
            columns={columns}
            rows={qnas}
            initialSort={{ key: null, dir: "asc" }}
            defaultPageSize={pageSize}
            onExport={{}}
            noDataText={t("noQnaPairsFound")}
            page={page}
            setPage={setPage}
            totalPages={Math.max(1, Math.ceil(totalCount / pageSize))}
          />
        </div>
      </div>

      {isEditModalOpen && (
        <QnAEditModal
          qna={editingQnA}
          onSave={handleSaveEdit}
          onClose={() => {
            setIsEditModalOpen(false);
            setEditingQnA(null);
          }}
          selectedLanguage={selectedLanguage}
        />
      )}

      {deleteConfirmId && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-lg p-4 sm:p-6 max-w-md w-full">
            <h3 className="text-base sm:text-lg font-semibold mb-3 sm:mb-4">{t("confirmDelete")}</h3>
            <p className="text-sm sm:text-base text-gray-600 mb-4 sm:mb-6">
              {t("deleteQnaConfirm")}
            </p>
            <div className="flex flex-col sm:flex-row justify-end gap-2 sm:gap-3">
              <button
                onClick={() => setDeleteConfirmId(null)}
                className="px-4 py-2 border border-gray-300 rounded-md text-gray-700 hover:bg-gray-50 text-sm sm:text-base order-2 sm:order-1"
              >
                {t("cancel")}
              </button>
              <button
                onClick={() => handleDelete(deleteConfirmId)}
                className="px-4 py-2 bg-red-600 text-white rounded-md hover:bg-red-700 text-sm sm:text-base order-1 sm:order-2"
              >
                {t("delete")}
              </button>
            </div>
          </div>
        </div>
      )}

      {loading && <Loader message={t("loading")} fullscreen />}
    </div>
  );
};

export default AzureQnA;

