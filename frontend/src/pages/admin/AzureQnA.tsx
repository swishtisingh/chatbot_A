import React, { useEffect, useState } from "react";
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

  const adminEmail = getAdminEmail();
  const language = selectedLanguage === "Japanese" ? "ja" : "en";

  // Helper function to parse and format error messages
  const parseErrorMessage = (error: any, defaultMessage: string = t("invalidInput")): string => {
    if (!error) return defaultMessage;
    
    const errorMessage = error.message || error.toString() || "";
    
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

  const fetchQnAs = async () => {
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
      });
      setQnas(response.value || []);
      // Use totalCount from backend, which represents total records (not just current page)
      setTotalCount(response.totalCount || 0);
    } catch (err: any) {
      setError(err.message || t("failedToLoadQnaPairs"));
      setSnackbar({ open: true, message: err.message || t("failedToLoadQnaPairs"), variant: "error" });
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
        // Reset to first page after add
        setPage(1);
        await fetchQnAs();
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
      // Reset to first page after edit
      setPage(1);
      await fetchQnAs();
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
      await deleteQnA({
        qnaId,
        language,
        adminEmail,
      });
      setSnackbar({ open: true, message: t("qnaDeletedSuccessfully"), variant: "success" });
      setDeleteConfirmId(null);
      // Reset to first page after delete
      setPage(1);
      await fetchQnAs();
    } catch (err: any) {
      const errorMessage = parseErrorMessage(err, t("failedToDeleteQna"));
      setSnackbar({ open: true, message: errorMessage, variant: "error" });
    } finally {
      setLoading(false);
    }
  };

  const columns = [
    {
      key: "questions",
      header: t("questions"),
      width: "min-w-[300px]",
      render: (row: QnAPair) => (
        <div className="space-y-1">
          {row.questions.slice(0, 2).map((q, idx) => (
            <div key={idx} className="text-sm text-gray-800">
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
      width: "min-w-[400px]",
      render: (row: QnAPair) => {
        const decodedAnswer = decodeHtml64(row.answer);
        const preview = decodedAnswer.length > 200 
          ? decodedAnswer.substring(0, 200) + "..." 
          : decodedAnswer;
        return (
          <div
            className="text-sm text-gray-700 line-clamp-3"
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
      width: "min-w-[120px]",
      align: "text-right",
      render: (row: QnAPair) => (
        <div className="flex items-center justify-end gap-2">
          <button
            onClick={() => handleEdit(row)}
            className="p-2 text-[#083F4B] hover:bg-gray-100 rounded-full transition-colors"
            title={t("edit")}
          >
            <Pencil className="w-4 h-4" />
          </button>
          <button
            onClick={() => setDeleteConfirmId(row.id)}
            className="p-2 text-red-600 hover:bg-red-50 rounded-full transition-colors"
            title={t("delete")}
          >
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      ),
      sortValue: () => "",
    },
  ];

  return (
    <div className="p-6 h-full overflow-y-auto bg-white rounded-lg" style={{ scrollbarWidth: "none" }}>
      <div className="rounded-2xl border border-gray-200 bg-white">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between px-6 py-5">
          <h2 className="text-2xl font-semibold">{t("qnaManagement")}</h2>
          <div className="flex items-center gap-3">
            <div className="relative w-full sm:w-96">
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
                className="absolute right-1 top-1/2 -translate-y-1/2 p-1.5 rounded-full bg-[#083F4B] text-white hover:opacity-95"
              >
                <FiSearch className="w-4 h-4" />
              </button>
            </div>
            <button
              onClick={handleAdd}
              className="inline-flex items-center gap-2 rounded-full bg-[#083F4B] text-white px-5 py-2.5 text-sm hover:opacity-95"
            >
              <Plus className="w-4 h-4" />
              {t("addQnaPair")}
            </button>
          </div>
        </div>

        {error && <div className="px-6 py-2 text-red-500 text-center">{error}</div>}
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
            initialSort={{ key: "questions", dir: "asc" }}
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
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg p-6 max-w-md w-full mx-4">
            <h3 className="text-lg font-semibold mb-4">{t("confirmDelete")}</h3>
            <p className="text-gray-600 mb-6">
              {t("deleteQnaConfirm")}
            </p>
            <div className="flex justify-end gap-3">
              <button
                onClick={() => setDeleteConfirmId(null)}
                className="px-4 py-2 border border-gray-300 rounded-md text-gray-700 hover:bg-gray-50"
              >
                {t("cancel")}
              </button>
              <button
                onClick={() => handleDelete(deleteConfirmId)}
                className="px-4 py-2 bg-red-600 text-white rounded-md hover:bg-red-700"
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

