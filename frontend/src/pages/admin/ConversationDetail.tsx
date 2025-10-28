import React from "react";
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { useSafeNavigate } from "@/components/SafeNavLink";
import { getAllMessages, exportMessages } from "../../services/adminDashboardService";
import Loader from "./components/Loader";
import DataTable from "./components/DataTable";
import { GoDownload } from "react-icons/go";
import { ChevronDown } from "lucide-react";
import { FaArrowLeft } from "react-icons/fa6";
import { all } from "axios";
import { getAdminEmail } from "@/utils/sessionStorage";
import { useAdminLanguage } from "../../contexts/AdminLanguageContext";
import { useTranslation } from "@/utils/translations";

export default function ConversationDetail() {
  const navigate = useSafeNavigate();
  const { chatId } = useParams();
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState<Array<{ id: number; message_text: string; comments: string | null; is_failed: number; role: string }>>([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [statusFilter, setStatusFilter] = useState<'success' | 'failed' | 'all' |undefined>(undefined);
  const [sortDropdownOpen, setSortDropdownOpen] = useState(false);

  // Get admin email from sessionStorage
  const adminEmail = getAdminEmail();
  const { selectedLanguage } = useAdminLanguage();
  const { t } = useTranslation(selectedLanguage);
  
  // Helper to load messages
  const loadMessages = async (pageArg = page, statusArg = statusFilter) => {
    if (!chatId) return;
    setLoading(true);
    try {
      const apiStatus = statusArg === 'all' ? undefined : statusArg;
      const res = await getAllMessages({ 
        chat_id: String(chatId), 
        page: pageArg, 
        page_size: 10, 
        adminEmail: adminEmail,
        status: apiStatus
      });
      setMessages(res.data || []);
      setTotalPages(res.total_pages);
      if (pageArg > res.total_pages && res.total_pages > 0) {
        setPage(res.total_pages);
      } else if (res.total_pages === 0) {
        setPage(1);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMessages();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chatId, page]);

  // Handle status filter change
  const handleStatusFilter = async (status: 'success' | 'failed' | 'all' | undefined) => {
    setStatusFilter(status);
    setPage(1);
    await loadMessages(1, status);
  };

  // Table columns (Conversation, Remarks, Status)
  const columns = [
    {
      key: 'conversation',
      header: t('conversation'),
      width: 'min-w-[420px]',
      render: (row: any) => (
        <div className="text-gray-600">
          <div className="font-bold uppercase mb-1">
            {row.role === 'bot' ? 'BOT' : 'USER'}:
          </div>
          <div className="font-medium">
            {row.conversation}
          </div>
        </div>
      )
    },
    {
      key: 'remarks',
      header: t('remarks'),
      width: 'min-w-[260px]',
      render: (row: any) => (
        <span className="font-medium text-gray-600">
          {row.remarks}
        </span>
      )
    },
    {
      key: 'status',
      header: t('status'),
      width: 'min-w-[140px]',
      align: 'text-left',
      sortValue: (row: any) => (row._is_failed ? 0 : 1),
      render: (row: any) => (
        <span className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm ring-1 ${row._is_failed ? 'bg-red-50 text-red-700 ring-red-200' : 'bg-emerald-50 text-emerald-700 ring-emerald-200'}`}>
          <span className={`inline-block h-2 w-2 rounded-full ${row._is_failed ? 'bg-red-500' : 'bg-emerald-500'}`} />
          {row._is_failed ? t('failed') : t('success')}
        </span>
      )
    }
  ];

  // Map API messages to table rows
  const rows = messages.map((m, idx) => ({
    id: m.id || idx, // Use message ID from API if available
    conversation: m.message_text,
    remarks: m.comments ? m.comments : "-",
    status: m.is_failed ? 'Failed' : 'Success',
    _is_failed: m.is_failed,
    role: m.role,
    messageId: m.id, // Store original message ID
  }));

  // Close dropdown on outside click
  React.useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (!(e.target as Element).closest('.sort-dropdown')) {
        setSortDropdownOpen(false);
      }
    }
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, []);

  return (
    <div className="p-6 bg-white space-y-6 h-full overflow-y-auto bg-[#F6F8F9] rounded-lg" style={{ scrollbarWidth: 'none' }}>
      <div className="border border-gray-200 bg-white relative rounded-2xl">
        <div className="flex flex-col gap-4 px-4 py-4 border-b border-gray-200 sm:px-6 lg:flex-row lg:items-center lg:justify-between lg:gap-6">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:gap-3">
            <div className="flex items-center gap-2 sm:gap-3">
              <button onClick={() => navigate('/admin/conversations')} className="text-[#083F4B] hover:underline text-lg"><FaArrowLeft />
              </button>
              <h3 className="text-lg font-semibold sm:text-xl">{t('conversationDetail')}</h3>
            </div>
            <div className="text-xs px-2 py-1 rounded-full border border-[#2F99B0] text-[#014554] bg-sky-50 sm:text-sm sm:px-3 sm:py-2 self-start">{t('chatId')}: #{chatId}</div>
          </div>
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-3 lg:flex-shrink-0">
            <button
              className="inline-flex items-center justify-center gap-2 rounded-full bg-[#083F4B] text-white px-4 py-2 text-sm hover:opacity-95"
              onClick={async () => {
                if (!chatId) return;
                setLoading(true);
                try {
                  await exportMessages({ session_id: String(chatId), adminEmail: adminEmail });
                } finally {
                  setLoading(false);
                }
              }}
            >
              <GoDownload className="text-base" aria-hidden="true" />
              {t('exportButton')}
            </button>
            <div className="relative sort-dropdown">
              <button 
                className="inline-flex items-center justify-center gap-2 rounded-full border border-gray-200 text-slate-700 px-4 py-2 text-sm hover:bg-gray-50 w-full sm:w-auto"
                onClick={() => setSortDropdownOpen(!sortDropdownOpen)}
              >
                {t('sortBy')} <ChevronDown className="w-4 h-4" />
              </button>
              {sortDropdownOpen && (
                <div className="absolute right-0 top-full mt-1 w-full bg-white border border-gray-200 rounded-md shadow-lg z-10 sm:w-48">
                  <button
                    className="w-full text-left px-4 py-2 text-sm hover:bg-gray-50"
                    onClick={() => {
                      handleStatusFilter('all');
                      setSortDropdownOpen(false);
                    }}
                  >
                    {t('allMessages')}
                  </button>
                  <button
                    className="w-full text-left px-4 py-2 text-sm hover:bg-gray-50"
                    onClick={() => {
                      handleStatusFilter('success');
                      setSortDropdownOpen(false);
                    }}
                  >
                    {t('success')}
                  </button>
                  <button
                    className="w-full text-left px-4 py-2 text-sm hover:bg-gray-50"
                    onClick={() => {
                      handleStatusFilter('failed');
                      setSortDropdownOpen(false);
                    }}
                  >
                    {t('failed')}
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
        <div>
          <DataTable
            columns={columns}
            rows={rows}
            initialSort={{ key: 'id', dir: 'asc' }}
            defaultPageSize={10}
            onExport={() => {}}
            page={page}
            setPage={setPage}
            totalPages={totalPages}
          />
        </div>
        {loading && (
          <div className="absolute inset-0 flex items-center justify-center bg-white bg-opacity-60 z-50">
            <Loader />
          </div>
        )}
      </div>
    </div>
  );
}


