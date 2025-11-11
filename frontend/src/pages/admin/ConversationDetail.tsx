import React from "react";
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { useSafeNavigate } from "@/components/SafeNavLink";
import { getAllMessages, exportMessages, Message } from "../../services/adminDashboardService";
import Loader from "./components/Loader";
import DataTable from "./components/DataTable";
import { GoDownload } from "react-icons/go";
import { ChevronDown } from "lucide-react";
import { FaArrowLeft } from "react-icons/fa6";
import { getAdminEmail } from "@/utils/sessionStorage";
import { useAdminLanguage } from "../../contexts/AdminLanguageContext";
import { useTranslation } from "@/utils/translations";

export default function ConversationDetail() {
  const navigate = useSafeNavigate();
  const { chatId } = useParams();
  const [loading, setLoading] = useState(false);
  const [conversations, setConversations] = useState<Message[][]>([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [statusFilter, setStatusFilter] = useState<'success' | 'failed' | 'all' |undefined>('all');
  const [sortDropdownOpen, setSortDropdownOpen] = useState(false);

  // Get admin email from sessionStorage
  const adminEmail = getAdminEmail();
  const { selectedLanguage } = useAdminLanguage();
  const { t } = useTranslation(selectedLanguage);

  // Render helper to enhance and safely display HTML or plain text content from bot
  const processHtml = (raw: string) => {
    try {
      const input = raw || '';

      // Check if the input contains HTML tags
      const containsHtml = /<[a-z][\s\S]*>/i.test(input);

      if (containsHtml) {
        // Fix common HTML issues
        let processed = input
          // Fix unclosed or malformed links
          .replace(/<a\s+href="([^"]+)"\s+target="[^"]*"\s*([^>]*)>/g, 
            '<a href="$1" target="_blank" rel="noopener noreferrer" class="text-blue-600 hover:underline">')
          // Add proper classes to bold tags
          .replace(/<b>/g, '<strong class="text-lg font-semibold block mb-4">')
          .replace(/<\/b>/g, '</strong>')
          // Remove nested and empty paragraphs
          .replace(/<p>\s*<p>/g, '<p>')
          .replace(/<\/p>\s*<\/p>/g, '</p>')
          .replace(/<p>\s*<\/p>/g, '')
          // Add proper spacing and structure to paragraphs
          .replace(/<p>/g, '<div class="space-y-2">');

        // Process Japanese bullet points and structure
        processed = processed.replace(/・([^・\n]+)/g, 
          '<div class="flex gap-2 ml-4">・<span>$1</span></div>'
        );

        // Fix numbered sections and improve structure
        processed = processed.replace(/(\d+\))\s*([^・\n]+)/g, 
          '<div class="font-semibold mt-4 mb-2">$1 $2</div>'
        );

        // Clean up the final HTML structure
        const div = document.createElement('div');
        div.innerHTML = processed;
        
        // Ensure all links have proper attributes and styling
        div.querySelectorAll('a').forEach(a => {
          a.setAttribute('target', '_blank');
          a.setAttribute('rel', 'noopener noreferrer');
          if (!a.classList.contains('text-blue-600')) {
            a.classList.add('text-blue-600', 'hover:underline');
          }
          // Add proper spacing around the link
          a.classList.add('inline-block', 'mt-2');
        });

        return `<div class="space-y-2">${div.innerHTML}</div>`;
      }

      // If not HTML, process as markdown
      let processed = input;

      // Process markdown links
      processed = processed.replace(
        /\[([^\]]+)\]\(([^)]+)\)/g,
        (_, text, url) => `<a href="${url}" target="_blank" rel="noopener noreferrer" class="text-blue-600 hover:underline">${text}</a>`
      );

      // Process bold text
      processed = processed.replace(
        /\*\*([^*]+)\*\*/g,
        '<strong class="font-semibold">$1</strong>'
      );

      // Process text into paragraphs first
      processed = processed
        .split('\n\n')
        .map(para => {
          // Handle bullet points within each paragraph
          if (para.includes('•')) {
            const lines = para.split('\n');
            return lines.map(line => {
              const trimmed = line.trim();
              if (trimmed.startsWith('•')) {
                return `<div class="flex items-center py-1.5 px-4 my-1 hover:bg-gray-50 rounded-lg transition-colors">
                  <span class="text-gray-400 mr-2">•</span>
                  <span>${trimmed.substring(1).trim()}</span>
                </div>`;
              }
              return `<div class="mb-4">${line}</div>`;
            }).join('');
          }
          return `<div class="mb-4">${para}</div>`;
        })
        .join('\n');

      // Ensure proper styling for the entire content
      const div = document.createElement('div');
      div.innerHTML = processed;

      // Style links
      div.querySelectorAll('a').forEach(a => {
        a.setAttribute('target', '_blank');
        a.setAttribute('rel', 'noopener noreferrer');
        if (!a.classList.contains('text-blue-600')) {
          a.classList.add('text-blue-600', 'hover:underline');
        }
      });

      return `<div class="space-y-2">${div.innerHTML}</div>`;
    } catch (e) {
      return raw || '';
    }
  };
  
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
      setConversations(res.data || []);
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

  // Table columns (Conversation only)
  const columns = [
    {
      key: 'conversation',
      header: t('conversation'),
      width: 'min-w-full',
      render: (row: any) => (
        <div className="p-6 bg-gradient-to-br from-gray-50 to-gray-100 rounded-xl border border-gray-200">
          <div className="space-y-4">
            {row.messages.map((msg: Message, idx: number) => (
              <div
                key={msg.id || idx}
                className={`flex ${msg.role === 'bot' ? 'justify-start' : 'justify-end'} animate-in fade-in slide-in-from-bottom-2 duration-300`}
                style={{ animationDelay: `${idx * 50}ms` }}
              >
                <div
                  className={`max-w-[80%] rounded-2xl px-4 py-3 shadow-sm ${
                    msg.role === 'bot'
                      ? 'bg-white text-gray-800 border border-gray-200'
                      : 'bg-gradient-to-br from-[#083F4B] to-[#065561] text-white'
                  }`}
                  style={{
                    borderTopLeftRadius: msg.role === 'bot' ? '0.5rem' : '1rem',
                    borderTopRightRadius: msg.role === 'bot' ? '1rem' : '0.5rem'
                  }}
                >
                  <div className="flex items-center gap-2 mb-2">
                    {msg.role === 'bot' ? (
                      <div className="flex items-center gap-1.5">
                        <div className="w-6 h-6 bg-gradient-to-br from-blue-500 to-blue-600 rounded-full flex items-center justify-center">
                          <span className="text-xs">🤖</span>
                        </div>
                        <span className="text-xs font-semibold text-gray-600">Bot</span>
                      </div>
                    ) : (
                      <div className="flex items-center gap-1.5">
                        <div className="w-6 h-6 bg-gradient-to-br from-teal-400 to-teal-500 rounded-full flex items-center justify-center">
                          <span className="text-xs">👤</span>
                        </div>
                        <span className="text-xs font-semibold text-white/90">User</span>
                      </div>
                    )}
                    {msg.role === 'bot' && (
                      <span className={`ml-auto inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium ${
                        msg.is_failed === 1 
                          ? 'bg-red-100 text-red-600' 
                          : 'bg-emerald-100 text-emerald-600'
                      }`}>
                        <span className={`w-1.5 h-1.5 rounded-full ${
                          msg.is_failed === 1 ? 'bg-red-500' : 'bg-emerald-500'
                        }`}></span>
                        {msg.is_failed === 1 ? 'Failed' : 'Success'}
                      </span>
                    )}
                  </div>
                  {msg.role === 'bot' ? (
                    <div
                      className={`text-sm leading-relaxed break-words ${msg.role === 'bot' ? 'text-gray-700' : 'text-white'}`}
                      dangerouslySetInnerHTML={{ __html: processHtml(msg.message_text || '') }}
                    />
                  ) : (
                    <div className={`text-sm leading-relaxed whitespace-pre-wrap break-words ${msg.role === 'bot' ? 'text-gray-700' : 'text-white'}`}>
                      {msg.message_text}
                    </div>
                  )}
                  {msg.comments && msg.comments.trim() !== '' && (
                    <div className={`mt-3 pt-3 border-t ${msg.role === 'bot' ? 'border-gray-200' : 'border-white/20'}`}>
                      <div className={`text-xs font-semibold mb-1 ${msg.role === 'bot' ? 'text-amber-600' : 'text-amber-300'}`}>
                        Remarks:
                      </div>
                      <div className={`text-xs leading-relaxed whitespace-pre-wrap break-words ${msg.role === 'bot' ? 'text-amber-700' : 'text-white/90'}`}>
                        {msg.comments}
                      </div>
                    </div>
                  )}
                  <div className={`text-xs mt-2 opacity-70 ${msg.role === 'bot' ? 'text-gray-500' : 'text-white/70'}`}>
                    {new Date(msg.created_utc).toLocaleString()}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )
    }
  ];

  // Map conversations to table rows
  const rows = conversations.map((conversation, idx) => ({
    id: idx,
    messages: conversation,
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

  // Get display text based on current filter
  const getSortButtonText = () => {
    if (statusFilter === 'success') {
      return `${t('sortBy')}: ${t('success')}`;
    } else if (statusFilter === 'failed') {
      return `${t('sortBy')}: ${t('failed')}`;
    } else {
      return `${t('sortBy')}: ${t('all')}`;
    }
  };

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
            {/* <div className="text-xs px-2 py-1 rounded-full border border-[#2F99B0] text-[#014554] bg-sky-50 sm:text-sm sm:px-3 sm:py-2 self-start">{t('chatId')}: #{chatId}</div> */}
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
            {/* <div className="relative sort-dropdown">
              <button 
                className="inline-flex items-center justify-center gap-2 rounded-full border border-gray-200 text-slate-700 px-4 py-2 text-sm hover:bg-gray-50 w-full sm:w-auto"
                onClick={() => setSortDropdownOpen(!sortDropdownOpen)}
              >
                {getSortButtonText()} <ChevronDown className="w-4 h-4" />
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
            </div> */}
          </div>
        </div>
        <div>
          <DataTable
            columns={columns}
            rows={rows}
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


