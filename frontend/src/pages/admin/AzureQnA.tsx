import React, { useEffect, useState, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { FiSearch } from "react-icons/fi";
import { Pencil, Trash2, Plus, Upload, Download, RefreshCw } from "lucide-react";
import DataTable from "./components/DataTable";
import Loader from "./components/Loader";
import Snackbar from "./components/Snackbar";
import QnAEditModal from "./components/QnAEditModal";
import { getQnAs, updateQnA, deleteQnA, addQnA, bulkUploadQnA, getBulkUploadStatus, exportQnA, syncQnA, QnAPair } from "../../services/adminDashboardService";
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
  
  // Bulk upload state
  const [isBulkUploadOpen, setIsBulkUploadOpen] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadResult, setUploadResult] = useState<any>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [uploadStatus, setUploadStatus] = useState<string>("");
  const [currentJobId, setCurrentJobId] = useState<string | null>(null);
  const pollingIntervalRef = useRef<NodeJS.Timeout | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Export state
  const [isExporting, setIsExporting] = useState(false);
  
  // Sync state
  const [isSyncing, setIsSyncing] = useState(false);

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

  const fetchQnAs = async (cacheBust: boolean = false, pageOverride?: number) => {
    setLoading(true);
    setError(null);
    try {
      const pageToUse = pageOverride !== undefined ? pageOverride : page;
      const skip = (pageToUse - 1) * pageSize;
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

  const handleBulkUploadClick = () => {
    fileInputRef.current?.click();
  };

  const handleExport = async () => {
    setIsExporting(true);
    try {
      await exportQnA({
        language,
        adminEmail,
      });
      setIsExporting(false);
      setSnackbar({
        open: true,
        message: t("exportSuccessful") || "QnA exported successfully",
        variant: "success",
      });
    } catch (err: any) {
      setIsExporting(false);
      const errorMessage = err.message || t("failedToExportQna") || "Failed to export QnA";
      setSnackbar({ open: true, message: errorMessage, variant: "error" });
    }
  };

  const handleSync = async () => {
    setIsSyncing(true);
    try {
      const result = await syncQnA({
        language,
        adminEmail,
      });
      setIsSyncing(false);
      setSnackbar({
        open: true,
        message: result.message || t("syncSuccessful") || "QnA project synced successfully",
        variant: "success",
      });
    } catch (err: any) {
      setIsSyncing(false);
      const errorMessage = err.message || t("failedToSyncQna") || "Failed to sync QnA project";
      setSnackbar({ open: true, message: errorMessage, variant: "error" });
    }
  };

  // Cleanup polling on unmount
  useEffect(() => {
    return () => {
      if (pollingIntervalRef.current) {
        clearInterval(pollingIntervalRef.current);
      }
    };
  }, []);

  const pollUploadStatus = async (jobId: string) => {
    try {
      const status = await getBulkUploadStatus(jobId, adminEmail);
      
      setUploadProgress(status.progress);
      setUploadStatus(status.status);
      
      // Update status messages based on current status
      if (status.status === 'parsing') {
        setIsUploading(false);
        setIsProcessing(true);
      } else if (status.status === 'uploading_blob' || status.status === 'uploading_qnas') {
        setIsUploading(false);
        setIsProcessing(true);
      } else if (status.status === 'deploying') {
        setIsUploading(false);
        setIsProcessing(true);
      } else if (status.status === 'completed') {
        setIsUploading(false);
        setIsProcessing(false);
        
        // Stop polling
        if (pollingIntervalRef.current) {
          clearInterval(pollingIntervalRef.current);
          pollingIntervalRef.current = null;
        }
        
        // Set result
        if (status.result) {
          setUploadResult(status.result);
          
          if (status.result.status === 'success' && status.result.imported) {
            setSnackbar({ 
              open: true, 
              message: status.result.deployed 
                ? "Bulk upload completed successfully" 
                : `Upload succeeded but deployment failed: ${status.result.deployment_warning || 'Unknown error'}`,
              variant: status.result.deployed ? "success" : "error" 
            });
            
            // Refresh QnA list after successful upload
            setTimeout(() => {
              isManualUpdateRef.current = true;
              setPage(1);
              fetchQnAs(true, 1);
            }, 1000);
          } else {
            setSnackbar({ 
              open: true, 
              message: status.result.errors?.join(', ') || "Bulk upload completed with errors", 
              variant: "error" 
            });
          }
        }
        
        setCurrentJobId(null);
        return;
      } else if (status.status === 'failed') {
        setIsUploading(false);
        setIsProcessing(false);
        
        // Stop polling
        if (pollingIntervalRef.current) {
          clearInterval(pollingIntervalRef.current);
          pollingIntervalRef.current = null;
        }
        
        const errorMessage = status.error || "Bulk upload failed";
        setSnackbar({ open: true, message: errorMessage, variant: "error" });
        setUploadResult({ status: 'error', errors: [errorMessage] });
        setCurrentJobId(null);
        return;
      }
    } catch (err: any) {
      // If polling fails, stop polling and show error
      if (pollingIntervalRef.current) {
        clearInterval(pollingIntervalRef.current);
        pollingIntervalRef.current = null;
      }
      setIsUploading(false);
      setIsProcessing(false);
      const errorMessage = err.message || "Failed to check upload status";
      setSnackbar({ open: true, message: errorMessage, variant: "error" });
      setUploadResult({ status: 'error', errors: [errorMessage] });
      setCurrentJobId(null);
    }
  };

  const handleFileSelect = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;

    // Validate file type
    const fileExt = file.name.split('.').pop()?.toLowerCase();
    if (fileExt !== 'xlsx' && fileExt !== 'xls') {
      setSnackbar({ open: true, message: "Only Excel files (.xlsx, .xls) are supported", variant: "error" });
      return;
    }

    // Validate file size (50MB max)
    if (file.size > 50 * 1024 * 1024) {
      setSnackbar({ open: true, message: "File size exceeds maximum (50MB)", variant: "error" });
      return;
    }

    setIsBulkUploadOpen(true);
    setIsUploading(true);
    setIsProcessing(false);
    setUploadProgress(0);
    setUploadResult(null);
    setUploadStatus("pending");

    try {
      // Start upload and get job ID
      const jobResponse = await bulkUploadQnA({
        file,
        language,
        adminEmail,
        onProgress: (progress) => {
          // File upload progress (0-10%)
          setUploadProgress(Math.min(progress, 10));
        }
      });

      const jobId = jobResponse.jobId;
      setCurrentJobId(jobId);
      setUploadStatus("pending");
      setUploadProgress(10); // File uploaded, now processing

      // Start polling for status
      setIsUploading(false);
      setIsProcessing(true);
      
      // Poll immediately first time
      await pollUploadStatus(jobId);
      
      // Then poll every 10 seconds
      pollingIntervalRef.current = setInterval(() => {
        pollUploadStatus(jobId);
      }, 10000);
      
    } catch (err: any) {
      setIsUploading(false);
      setIsProcessing(false);
      const errorMessage = err.message || "Bulk upload failed";
      setSnackbar({ open: true, message: errorMessage, variant: "error" });
      setUploadResult({ status: 'error', errors: [errorMessage] });
      
      // Stop polling if it was started
      if (pollingIntervalRef.current) {
        clearInterval(pollingIntervalRef.current);
        pollingIntervalRef.current = null;
      }
      setCurrentJobId(null);
    } finally {
      // Reset file input
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    }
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
          await fetchQnAs(true, 1); // Use cache-busting and explicitly fetch page 1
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
    try {
      await updateQnA({
        qnaId: editingQnA.id,
        language,
        questions,
        answer,
        adminEmail,
      });
      
      // Update the local state directly without fetching from API
      // This avoids race conditions where fetch happens too early
      // Remove the "Q) {{input.text}}" prefix from answer before displaying (same as GET API does)
      let cleanedAnswer = answer.trim();
      // Remove the prefix if it exists (matching backend logic)
      cleanedAnswer = cleanedAnswer.replace(/<b>\s*Q\)\s*\{\{input\.text\}\}\s*<\/b>\s*/gi, '');
      cleanedAnswer = cleanedAnswer.replace(/Q\)\s*\{\{input\.text\}\}\s*/gi, '');
      // Remove empty <p></p> tags
      cleanedAnswer = cleanedAnswer.replace(/<p>\s*<\/p>/g, '');
      cleanedAnswer = cleanedAnswer.replace(/<p>\s*<p>/g, '<p>');
      cleanedAnswer = cleanedAnswer.replace(/<\/p>\s*<\/p>/g, '</p>');
      cleanedAnswer = cleanedAnswer.trim();
      
      setQnas(prevQnas => 
        prevQnas.map(qna => 
          qna.id === originalQnaId 
            ? { ...qna, questions, answer: cleanedAnswer } 
            : qna
        )
      );
      
      setSnackbar({ open: true, message: t("qnaUpdatedSuccessfully"), variant: "success" });
      setIsEditModalOpen(false);
      setEditingQnA(null);
    } catch (err: any) {
      const errorMessage = parseErrorMessage(err, t("failedToUpdateQna"));
      setSnackbar({ open: true, message: errorMessage, variant: "error" });
      // If update fails, refetch to restore correct state
      await fetchQnAs(true);
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (qnaId: string) => {
    setLoading(true);
    // Store the deleted item in case we need to restore it
    const deletedItem = qnas.find(qna => qna.id === qnaId);
    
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
      // No fetch call - changes handled on frontend only
      // Data will be refreshed when page is reloaded
    } catch (err: any) {
      // If delete fails, restore the item to the list
      if (deletedItem) {
        setQnas(prevQnas => {
          // Restore the item in its original position (if we can determine it)
          // For simplicity, just add it back to the end
          return [...prevQnas, deletedItem];
        });
        setTotalCount(prevCount => prevCount + 1);
      }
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
        
        // Extract text content from HTML, including table data
        const extractTextFromHtml = (html: string, maxLength: number = 200): string => {
          // Create a temporary div to parse HTML
          const tempDiv = document.createElement('div');
          tempDiv.innerHTML = html;
          
          // Function to extract text from a node recursively
          const extractText = (node: Node): string => {
            let text = '';
            
            if (node.nodeType === Node.TEXT_NODE) {
              text += node.textContent || '';
            } else if (node.nodeType === Node.ELEMENT_NODE) {
              const element = node as Element;
              
              // Handle tables specially - extract cell data
              if (element.tagName === 'TABLE') {
                const rows = element.querySelectorAll('tr');
                rows.forEach((row, rowIdx) => {
                  const cells = row.querySelectorAll('td, th');
                  const rowData: string[] = [];
                  cells.forEach(cell => {
                    const cellText = (cell.textContent || '').trim();
                    if (cellText) {
                      rowData.push(cellText);
                    }
                  });
                  if (rowData.length > 0) {
                    text += rowData.join(' | ') + ' ';
                  }
                });
              } else {
                // For other elements, recursively extract text
                for (let child = element.firstChild; child; child = child.nextSibling) {
                  text += extractText(child);
                }
              }
            }
            
            return text;
          };
          
          let textContent = extractText(tempDiv);
          
          // Clean up extra whitespace
          textContent = textContent.replace(/\s+/g, ' ').trim();
          
          // Truncate to max length
          if (textContent.length > maxLength) {
            textContent = textContent.substring(0, maxLength).trim() + '...';
          }
          
          return textContent;
        };
        
        const preview = extractTextFromHtml(decodedAnswer, 200);
        
        return (
          <div
            className="text-xs sm:text-xs md:text-sm text-gray-700 line-clamp-3 break-words"
            title={preview} // Show full preview on hover
          >
            {preview}
          </div>
        );
      },
      sortValue: (row: QnAPair) => {
        const decoded = decodeHtml64(row.answer);
        // Strip HTML for sorting
        const tempDiv = document.createElement('div');
        tempDiv.innerHTML = decoded;
        return tempDiv.textContent || tempDiv.innerText || '';
      },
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
              onClick={handleBulkUploadClick}
              className="inline-flex items-center justify-center gap-2 rounded-full bg-[#083F4B] text-white px-3 sm:px-4 md:px-5 py-2 sm:py-2 md:py-2.5 text-sm hover:opacity-95 whitespace-nowrap flex-shrink-0 w-full sm:w-auto"
            >
              <Upload className="w-4 h-4 flex-shrink-0" />
              <span className="hidden md:inline">{t("bulkUpload")}</span>
              <span className="md:hidden">{t("upload")}</span>
            </button>
            <button
              onClick={handleExport}
              disabled={isExporting || loading}
              className="inline-flex items-center justify-center gap-2 rounded-full bg-[#083F4B] text-white px-3 sm:px-4 md:px-5 py-2 sm:py-2 md:py-2.5 text-sm hover:opacity-95 whitespace-nowrap flex-shrink-0 w-full sm:w-auto"
            >
              <Download className="w-4 h-4 flex-shrink-0" />
              <span className="hidden md:inline">{t("exportQna")}</span>
              <span className="md:hidden">{t("export")}</span>
            </button>
            <button
              onClick={handleSync}
              disabled={isSyncing || loading}
              className="inline-flex items-center justify-center gap-2 rounded-full bg-[#083F4B] text-white px-3 sm:px-4 md:px-5 py-2 sm:py-2 md:py-2.5 text-sm hover:opacity-95 whitespace-nowrap flex-shrink-0 w-full sm:w-auto"
            >
              <RefreshCw className={`w-4 h-4 flex-shrink-0 ${isSyncing ? 'animate-spin' : ''}`} />
              <span className="hidden md:inline">{t("sync") || "Sync"}</span>
              <span className="md:hidden">{t("sync") || "Sync"}</span>
            </button>
            <button
              onClick={handleAdd}
              className="inline-flex items-center justify-center gap-2 rounded-full bg-[#083F4B] text-white px-3 sm:px-4 md:px-5 py-2 sm:py-2 md:py-2.5 text-sm hover:opacity-95 whitespace-nowrap flex-shrink-0 w-full sm:w-auto"
            >
              <Plus className="w-4 h-4 flex-shrink-0" />
              <span className="hidden md:inline">{t("addQnaPair")}</span>
              <span className="md:hidden">{t("add")}</span>
            </button>
            <input
              ref={fileInputRef}
              type="file"
              accept=".xlsx,.xls"
              onChange={handleFileSelect}
              className="hidden"
            />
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
            disableSorting={true}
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

      {loading && !isExporting && !isSyncing && <Loader message={t("loading")} fullscreen />}
      {isSyncing && <Loader message={t("syncingQnAPleaseWait") || "Syncing QnA project to Azure. Please wait..."} fullscreen />}

      {/* Export Modal */}
      {isExporting && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-lg p-4 sm:p-6 max-w-md w-full">
            <h3 className="text-base sm:text-lg font-semibold mb-4">{t("exportQna")}</h3>
            
            <div className="py-16">
              <div className="flex flex-col items-center justify-center">
                {/* Minimal smooth loader */}
                <div className="mb-6">
                  <svg className="animate-spin h-12 w-12 text-[#083F4B]" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                  </svg>
                </div>
                <p className="text-base text-gray-700 font-medium">
                  {t("exportingQnAPleaseWait") || "Exporting QnA, please wait..."}
                </p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Bulk Upload Modal */}
      {isBulkUploadOpen && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-lg p-4 sm:p-6 max-w-md w-full">
            <h3 className="text-base sm:text-lg font-semibold mb-4">{t("bulkUploadQnAPairs")}</h3>
            
            {isUploading || isProcessing ? (
              <div className="py-8">
                <div className="flex flex-col items-center justify-center space-y-4">
                  {/* Minimal smooth loader */}
                  <div>
                    <svg className="animate-spin h-12 w-12 text-[#083F4B]" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                    </svg>
                  </div>
                  
                  {/* Progress bar */}
                  <div className="w-full">
                    <div className="flex justify-between items-center mb-2">
                      <p className="text-sm text-gray-700 font-medium">
                        {isUploading ? "Uploading file..." : 
                         uploadStatus === 'parsing' ? `Parsing Excel file... (${uploadProgress}% complete)` :
                         uploadStatus === 'uploading_blob' ? "Uploading to storage..." :
                         uploadStatus === 'uploading_qnas' ? `Uploading QnA pairs... (${uploadProgress}% complete)` :
                         uploadStatus === 'deploying' ? "Deploying project..." :
                         "Processing..."}
                      </p>
                      <span className="text-sm text-gray-600 font-semibold">{uploadProgress}%</span>
                    </div>
                    <div className="w-full bg-gray-200 rounded-full h-2.5">
                      <div 
                        className="bg-[#083F4B] h-2.5 rounded-full transition-all duration-300 ease-out"
                        style={{ width: `${uploadProgress}%` }}
                      ></div>
                    </div>
                    {uploadStatus === 'parsing' && uploadProgress > 0 && uploadProgress < 15 && (
                      <p className="text-xs text-gray-500 mt-1">Reading and processing Excel rows...</p>
                    )}
                    {uploadStatus === 'uploading_qnas' && uploadProgress > 20 && uploadProgress < 80 && (
                      <p className="text-xs text-gray-500 mt-1">Uploading batches to Azure QnA...</p>
                    )}
                  </div>
                  
                  <p className="text-sm text-gray-500">
                    {t("uploadingQnAPleaseWait") || "Please wait while we process your file..."}
                  </p>
                </div>
              </div>
            ) : uploadResult ? (
              <div className="space-y-4">
                {uploadResult.status === 'success' ? (
                  <>
                    <div className="flex items-center gap-2 text-green-600">
                      <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
                        <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
                      </svg>
                      <span className="font-semibold">{t("uploadSuccessful")}</span>
                    </div>
                    <div className="space-y-3 text-sm">
                      <p className="text-gray-600"><strong>{t("file")}:</strong> {uploadResult.fileName}</p>
                      <div className="flex items-center gap-2">
                        <span className="text-green-600 font-semibold">✓ {t("successfulRecords")}:</span>
                        <span className="font-bold text-green-700">{uploadResult.uploaded || uploadResult.validRows || 0}</span>
                      </div>
                      {(uploadResult.failed && uploadResult.failed > 0) || (uploadResult.failedQnas && uploadResult.failedQnas.length > 0) || (uploadResult.errors && uploadResult.errors.length > 0) || (uploadResult.totalRows && uploadResult.totalRows > (uploadResult.uploaded || uploadResult.validRows || 0)) ? (
                        <div className="space-y-2">
                          <div className="flex items-center gap-2">
                            <span className="text-red-600 font-semibold">✗ {t("failedRecords")}:</span>
                            <span className="font-bold text-red-700">
                              {uploadResult.failed || uploadResult.failedQnas?.length || ((uploadResult.totalRows || 0) - (uploadResult.uploaded || uploadResult.validRows || 0))}
                            </span>
                          </div>
                          {uploadResult.failedQnas && uploadResult.failedQnas.length > 0 && (
                            <div className="mt-2 p-3 bg-red-50 border border-red-200 rounded-md max-h-60 overflow-y-auto">
                              <p className="text-xs font-semibold text-red-800 mb-2">{t("failedQuestions")}:</p>
                              <ul className="list-disc list-inside space-y-1 text-xs text-red-700">
                                {uploadResult.failedQnas.map((failedQna: any, idx: number) => (
                                  <li key={idx} className="break-words">
                                    <span className="font-medium">"{failedQna.question || 'Unknown question'}"</span>
                                    {failedQna.error && (
                                      <span className="text-red-600 text-xs ml-1">({failedQna.error.substring(0, 100)}{failedQna.error.length > 100 ? '...' : ''})</span>
                                    )}
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}
                        </div>
                      ) : null}
                      {uploadResult.deployment_warning && (
                        <p className="text-yellow-600 text-xs bg-yellow-50 p-2 rounded"><strong>{t("warning")}:</strong> {uploadResult.deployment_warning}</p>
                      )}
                    </div>
                  </>
                ) : (
                  <>
                    <div className="flex items-center gap-2 text-red-600">
                      <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
                        <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
                      </svg>
                      <span className="font-semibold">{t("uploadFailed")}</span>
                    </div>
                    <div className="text-sm text-red-600">
                      {uploadResult.errors && uploadResult.errors.length > 0 ? (
                        <ul className="list-disc list-inside space-y-1">
                          {uploadResult.errors.map((error: string, idx: number) => (
                            <li key={idx}>{error}</li>
                          ))}
                        </ul>
                      ) : (
                        <p>{t("unknownErrorOccurred")}</p>
                      )}
                    </div>
                  </>
                )}
                <div className="flex justify-end">
                  <button
                    onClick={() => {
                      setIsBulkUploadOpen(false);
                      setUploadResult(null);
                      setUploadProgress(0);
                      setUploadStatus("");
                      setCurrentJobId(null);
                      // Stop polling if still active
                      if (pollingIntervalRef.current) {
                        clearInterval(pollingIntervalRef.current);
                        pollingIntervalRef.current = null;
                      }
                    }}
                    className="px-4 py-2 bg-[#083F4B] text-white rounded-md hover:opacity-95 text-sm"
                  >
                    {t("close")}
                  </button>
                </div>
              </div>
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
};

export default AzureQnA;

