import React, { useEffect, useState } from "react";
import { FiSearch } from "react-icons/fi";
import { Pencil, Trash2 } from "lucide-react";
import DataTable from "./components/DataTable";
import Loader from "./components/Loader";
import Snackbar from "./components/Snackbar";
import QnAEditModal from "./components/QnAEditModal";
import { getQnAs, updateQnA, deleteQnA, QnAPair } from "../../services/adminDashboardService";
import { useTranslation } from "@/utils/translations";
import { getAdminEmail } from "@/utils/sessionStorage";
import { useAdminLanguage } from "../../contexts/AdminLanguageContext";
import { decodeHtml64 } from "@/utils/html64Decoder";

const AzureQnA: React.FC = () => {
  const { selectedLanguage } = useAdminLanguage();
  const { t } = useTranslation(selectedLanguage);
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
      setError(err.message || "Failed to load QnA pairs");
      setSnackbar({ open: true, message: err.message || "Failed to load QnA pairs", variant: "error" });
    } finally {
      setLoading(false);
    }
  };

  const handleEdit = (qna: QnAPair) => {
    setEditingQnA(qna);
    setIsEditModalOpen(true);
  };

  const handleSaveEdit = async (questions: string[], answer: string) => {
    if (!editingQnA) return;

    setLoading(true);
    try {
      await updateQnA({
        qnaId: editingQnA.id,
        language,
        questions,
        answer,
        adminEmail,
      });
      setSnackbar({ open: true, message: "QnA updated successfully", variant: "success" });
      setIsEditModalOpen(false);
      setEditingQnA(null);
      // Reset to first page after edit
      setPage(1);
      await fetchQnAs();
    } catch (err: any) {
      setSnackbar({ open: true, message: err.message || "Failed to update QnA", variant: "error" });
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
      setSnackbar({ open: true, message: "QnA deleted successfully", variant: "success" });
      setDeleteConfirmId(null);
      // Reset to first page after delete
      setPage(1);
      await fetchQnAs();
    } catch (err: any) {
      setSnackbar({ open: true, message: err.message || "Failed to delete QnA", variant: "error" });
    } finally {
      setLoading(false);
    }
  };

  const columns = [
    {
      key: "questions",
      header: "Questions",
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
              +{row.questions.length - 2} more
            </div>
          )}
        </div>
      ),
      sortValue: (row: QnAPair) => row.questions[0] || "",
    },
    {
      key: "answer",
      header: "Answer",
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
      header: "Actions",
      width: "min-w-[120px]",
      align: "text-right",
      render: (row: QnAPair) => (
        <div className="flex items-center justify-end gap-2">
          <button
            onClick={() => handleEdit(row)}
            className="p-2 text-[#083F4B] hover:bg-gray-100 rounded-full transition-colors"
            title="Edit"
          >
            <Pencil className="w-4 h-4" />
          </button>
          <button
            onClick={() => setDeleteConfirmId(row.id)}
            className="p-2 text-red-600 hover:bg-red-50 rounded-full transition-colors"
            title="Delete"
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
          <h2 className="text-2xl font-semibold">QNA Management</h2>
          <div className="relative w-full sm:w-48">
            <input
              type="text"
              placeholder="Search questions or answers..."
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
            noDataText="No QnA pairs found"
            page={page}
            setPage={setPage}
            totalPages={Math.max(1, Math.ceil(totalCount / pageSize))}
          />
        </div>
      </div>

      {isEditModalOpen && editingQnA && (
        <QnAEditModal
          qna={editingQnA}
          onSave={handleSaveEdit}
          onClose={() => {
            setIsEditModalOpen(false);
            setEditingQnA(null);
          }}
        />
      )}

      {deleteConfirmId && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg p-6 max-w-md w-full mx-4">
            <h3 className="text-lg font-semibold mb-4">Confirm Delete</h3>
            <p className="text-gray-600 mb-6">
              Are you sure you want to delete this QnA pair? This action cannot be undone.
            </p>
            <div className="flex justify-end gap-3">
              <button
                onClick={() => setDeleteConfirmId(null)}
                className="px-4 py-2 border border-gray-300 rounded-md text-gray-700 hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                onClick={() => handleDelete(deleteConfirmId)}
                className="px-4 py-2 bg-red-600 text-white rounded-md hover:bg-red-700"
              >
                Delete
              </button>
            </div>
          </div>
        </div>
      )}

      {loading && <Loader message="Loading..." fullscreen />}
    </div>
  );
};

export default AzureQnA;

