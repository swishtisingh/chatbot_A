import React from "react";
import { useEffect, useState } from "react";
import { useLocation, useParams } from "react-router-dom";
import { useSafeNavigate } from "@/components/SafeNavLink";
import { getAllMessages, exportMessages, exportFailedMessagesBySession, Message } from "../../services/adminDashboardService";
import Loader from "./components/Loader";
import DataTable from "./components/DataTable";
import { GoDownload } from "react-icons/go";
import { ChevronDown } from "lucide-react";
import { FaArrowLeft } from "react-icons/fa6";
import { FaThumbsUp, FaThumbsDown } from "react-icons/fa";
import { getAdminEmail } from "@/utils/sessionStorage";
import { useAdminLanguage } from "../../contexts/AdminLanguageContext";
import { useTranslation } from "@/utils/translations";

export default function ConversationDetail() {
  const navigate = useSafeNavigate();
  const { chatId } = useParams();
  const [loading, setLoading] = useState(false);
  const [conversations, setConversations] = useState<Message[]>([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [statusFilter, setStatusFilter] = useState<'success' | 'failed' | 'all' |undefined>('all');
  const [sortDropdownOpen, setSortDropdownOpen] = useState(false);
  const [exportDropdownOpen, setExportDropdownOpen] = useState(false);
  const location = useLocation();

  // Get admin email from sessionStorage
  const adminEmail = getAdminEmail();
  const { selectedLanguage } = useAdminLanguage();
  const { t } = useTranslation(selectedLanguage);
  const langCode = selectedLanguage === "Japanese" ? "ja" : "en";
  const titleFromState = (location.state as { title?: string } | null)?.title;
  const storedTitle = chatId ? sessionStorage.getItem(`conversationTitle_${chatId}`) : "";
  const chatTitle = (titleFromState || storedTitle || "").toString().trim();
  const safeChatTitle = chatTitle
    .replace(/[\\/:*?"<>|]/g, "_")
    .replace(/\s+/g, "_")
    .replace(/_+/g, "_")
    .replace(/^_+|_+$/g, "");
  const filePrefix = safeChatTitle ? `${safeChatTitle}_` : "";

  // Render helper to enhance and safely display HTML or plain text content from bot
  const processHtml = (raw: string) => {
    try {
      const input = raw || '';

      // Quick check for HTML
      const containsHtml = /<[a-z][\s\S]*>/i.test(input);

      // If it looks like HTML, parse and transform safely using DOM methods
      if (containsHtml) {
        const wrapper = document.createElement('div');
        wrapper.innerHTML = input;

        // Replace <b> with <strong> and keep classes
        wrapper.querySelectorAll('b').forEach(b => {
          const strong = document.createElement('strong');
          strong.className = 'text-lg font-semibold block mb-4';
          strong.innerHTML = b.innerHTML;
          b.replaceWith(strong);
        });

        // Ensure links are safe and styled
        wrapper.querySelectorAll('a').forEach(a => {
          a.setAttribute('target', '_blank');
          a.setAttribute('rel', 'noopener noreferrer');
          const existing = a.className || '';
          if (!existing.includes('text-blue-600')) {
            a.classList.add('text-blue-600', 'hover:underline');
          }
          a.classList.add('inline-block', 'mt-2');
        });

        // Process paragraphs but skip those inside tables (keep table structure intact)
        wrapper.querySelectorAll('p').forEach(p => {
          if (p.closest('table')) {
            // leave <p> inside tables as-is to preserve layout
            return;
          }

          // Handle bullet points (Japanese ・) and numbered lines inside non-table paragraphs
          const text = p.innerHTML || '';
          // If paragraph contains Japanese bullets, transform into flex rows
          if (/・/.test(text)) {
            const frag = document.createDocumentFragment();
            const lines = text.split(/\n+/).map(l => l.trim()).filter(Boolean);
            lines.forEach(line => {
              if (line.startsWith('・')) {
                const row = document.createElement('div');
                row.className = 'flex gap-2 ml-4';
                row.innerHTML = `・<span>${line.substring(1).trim()}</span>`;
                frag.appendChild(row);
              } else {
                const d = document.createElement('div');
                d.className = 'mb-4';
                d.innerHTML = line;
                frag.appendChild(d);
              }
            });
            p.replaceWith(frag);
            return;
          }

          // Handle numbered section like `1) Title`
          if (/^\s*\d+\)\s*/.test(text)) {
            const d = document.createElement('div');
            d.className = 'font-semibold mt-4 mb-2';
            d.innerHTML = text.replace(/^(\s*\d+\))\s*/, '$1 ');
            p.replaceWith(d);
            return;
          }

          // Otherwise convert plain <p> to a div with spacing (outside tables)
          const div = document.createElement('div');
          div.className = 'space-y-2';
          div.innerHTML = text;
          p.replaceWith(div);
        });

        // Style tables: wrap in responsive container and add utility classes to table/cells
        wrapper.querySelectorAll('table').forEach(table => {
          // If not already wrapped, wrap to allow horizontal scroll on small screens
          const parent = table.parentElement;
          if (!parent || !parent.classList || !parent.classList.contains('overflow-auto')) {
            const wrap = document.createElement('div');
            wrap.className = 'overflow-auto my-2';
            table.replaceWith(wrap);
            wrap.appendChild(table);
          }

          // Add basic table styling classes
          table.classList.add('min-w-full', 'border-collapse');
          table.querySelectorAll('th, td').forEach(cell => {
            cell.classList.add('border', 'p-2', 'align-top');
          });
        });

        // Ensure anchors are safe & styled, and remove duplicate raw URLs that immediately follow anchors
        wrapper.querySelectorAll('a').forEach(a => {
          a.setAttribute('target', '_blank');
          a.setAttribute('rel', 'noopener noreferrer');
          const existing = a.className || '';
          if (!existing.includes('text-blue-600')) {
            a.classList.add('text-blue-600', 'hover:underline');
          }
          a.classList.add('inline-block', 'mt-2');

          // Remove a following plain-text URL identical to the anchor href
          try {
            const href = a.getAttribute('href');
            let next = a.nextSibling;
            if (href && next && next.nodeType === Node.TEXT_NODE) {
              const txt = (next.nodeValue || '');
              const m = txt.match(/^\s*\(?\s*(https?:\/\/[^\s)]+)\s*\)?(\s*)/);
              if (m && m[1] === href) {
                const remainder = txt.replace(/^\s*\(?\s*(https?:\/\/[^\s)]+)\s*\)?(\s*)/, '');
                if (remainder.trim() === '') {
                  next.parentNode!.removeChild(next);
                } else {
                  next.nodeValue = remainder;
                }
              }
            }
          } catch (e) {
            // ignore
          }
        });

        return `<div class="space-y-2">${wrapper.innerHTML}</div>`;
      }

      // If not HTML, treat as markdown/plain text (unchanged behavior with small improvements)
      let processed = input;

      // Convert JS-like arrays in plain text to a human-friendly bulleted list.
      // Only match bracketed lists that contain commas or quoted items (to avoid matching markdown links like [Label](url)).
      // Examples handled:
      //   "Available categories: ['A', 'B']"
      //   "['A','B','C']"
      // The header (text before ':') is preserved as a bold label if present.
      processed = processed.replace(/([^\n\[]*?):?\s*\[([^\]]*['\"][^\]]*|[^\]]*,[^\]]*)\](?!\()/g, (_match, maybeHeader, listContent) => {
        const header = (maybeHeader || '').trim();
        // Split on commas, trim whitespace and surrounding quotes
        const items = listContent.split(',').map(s => s.trim().replace(/^['"]|['"]$/g, '')).filter(Boolean);
        const headerHtml = header && header !== '' ? `<div class="font-semibold mb-2">${header.replace(/:\s*$/,'')}:</div>` : '';
        const itemsHtml = items.map(i => `<div class="flex items-start py-1.5 px-0 my-1"><span class="text-gray-400 mr-2">•</span><span>${i}</span></div>`).join('');
        return `${headerHtml}${itemsHtml}`;
      });

      // Markdown links to styled anchors
      processed = processed.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_: string, text: string, url: string) =>
        `<a href="${url}" target="_blank" rel="noopener noreferrer" class="text-blue-600 hover:underline inline-block mt-2">${text}</a>`
      );

      // Bold
      processed = processed.replace(/\*\*([^*]+)\*\*/g, '<strong class="font-semibold">$1</strong>');

      // Convert double-newline paragraphs and handle simple bullets
      processed = processed
        .split('\n\n')
        .map(para => {
          const lines = para.split('\n').map(l => l.trim()).filter(Boolean);
          const hasDashBullets = lines.length > 0 && lines.every(l => l.startsWith('- '));
          if (hasDashBullets) {
            return `<ul class="list-disc list-inside space-y-1">${lines.map(l => `<li>${l.substring(2)}</li>`).join('')}</ul>`;
          }
          if (para.includes('•')) {
            return para
              .split('\n')
              .map(line => {
                const trimmed = line.trim();
                if (trimmed.startsWith('•')) {
                  return `<div class="flex items-center py-1.5 px-4 my-1 hover:bg-gray-50 rounded-lg transition-colors"><span class="text-gray-400 mr-2">•</span><span>${trimmed.substring(1).trim()}</span></div>`;
                }
                return `<div class="mb-4">${line}</div>`;
              })
              .join('');
          }
          return `<div class="mb-4">${para}</div>`;
        })
        .join('\n');

      const div = document.createElement('div');
      div.innerHTML = processed;

      // Style existing anchors
      div.querySelectorAll('a').forEach(a => {
        a.setAttribute('target', '_blank');
        a.setAttribute('rel', 'noopener noreferrer');
        const existing = a.className || '';
        if (!existing.includes('text-blue-600')) {
          a.classList.add('text-blue-600', 'hover:underline');
        }
        a.classList.add('inline-block', 'mt-2');
      });

      // Convert bare URLs in text nodes (not already inside an <a>) into anchors
      try {
        const urlRegex = /(https?:\/\/[^\s<)]+)/g;
        const walker = document.createTreeWalker(div, NodeFilter.SHOW_TEXT, null);
        const textNodes: Text[] = [];
        while (walker.nextNode()) {
          textNodes.push(walker.currentNode as Text);
        }

        // Cache existing anchors in this container to avoid duplicating the same URL
        const existingAnchors = Array.from(div.querySelectorAll('a')).map(a => a.getAttribute('href'));

        textNodes.forEach(textNode => {
          if (!textNode.nodeValue) return;
          if ((textNode.parentElement && textNode.parentElement.closest('a'))) return;
          if (!urlRegex.test(textNode.nodeValue)) return;

          const frag = document.createDocumentFragment();
          let lastIndex = 0;
          textNode.nodeValue.replace(urlRegex, (match, url, offset) => {
            const before = textNode.nodeValue!.slice(lastIndex, offset);
            if (before) frag.appendChild(document.createTextNode(before));

            // If this URL already exists as an anchor in the same container, do NOT render the raw URL
            const exists = existingAnchors.some(h => h === url);
            if (!exists) {
              const a = document.createElement('a');
              a.setAttribute('href', url);
              a.setAttribute('target', '_blank');
              a.setAttribute('rel', 'noopener noreferrer');
              a.classList.add('text-blue-600', 'hover:underline', 'inline-block', 'mt-2');
              a.textContent = url;
              frag.appendChild(a);
            }

            lastIndex = offset + match.length;
            return match;
          });
          const rest = textNode.nodeValue.slice(lastIndex);
          if (rest) frag.appendChild(document.createTextNode(rest));
          textNode.parentNode!.replaceChild(frag, textNode);
        });
      } catch (e) {
        // non-fatal
      }

      // Remove duplicate raw URL text that may appear immediately after an anchor with the same href
      div.querySelectorAll('a').forEach(a => {
        try {
          const href = a.getAttribute('href');
          let next = a.nextSibling;
          if (!href || !next) return;
          if (next.nodeType === Node.TEXT_NODE) {
            const txt = (next.nodeValue || '');
            const m = txt.match(/^\s*\(?\s*(https?:\/\/[^\s)]+)\s*\)?(\s*)/);
            if (m && m[1] === href) {
              const remainder = txt.replace(/^\s*\(?\s*(https?:\/\/[^\s)]+)\s*\)?(\s*)/, '');
              if (remainder.trim() === '') {
                next.parentNode!.removeChild(next);
              } else {
                next.nodeValue = remainder;
              }
            }
          }
        } catch (e) {
          // ignore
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
                        <span className="text-xs font-semibold text-white/90">{msg.user_name || 'User'}</span>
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
                        {msg.is_failed === 1 ? t('failed') : t('success')}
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
                  {msg.rating !== null && msg.rating !== undefined && (
                    <div className={`mt-3 inline-flex items-center gap-2 text-xs font-semibold ${
                      msg.rating === -1
                        ? 'text-red-600'
                        : 'text-emerald-600'
                    }`}>
                      <span>{t('rating')}</span>
                      {msg.rating === -1 ? (
                        <FaThumbsDown className="w-3.5 h-3.5" />
                      ) : (
                        <FaThumbsUp className="w-3.5 h-3.5" />
                      )}
                    </div>
                  )}
                  {msg.comments && msg.comments.trim() !== '' && (
                    <div className={`mt-3 pt-3 border-t ${msg.role === 'bot' ? 'border-gray-200' : 'border-white/20'}`}>
                      <div className={`text-xs font-semibold mb-1 ${msg.role === 'bot' ? 'text-amber-600' : 'text-amber-300'}`}>
                        {t('remarks')}:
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

  // Close dropdowns on outside click
  React.useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (!(e.target as Element).closest('.sort-dropdown')) {
        setSortDropdownOpen(false);
      }
      if (!(e.target as Element).closest('.export-dropdown')) {
        setExportDropdownOpen(false);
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
    <div className="p-6 space-y-6 h-full overflow-y-auto bg-[#F6F8F9] rounded-lg" style={{ scrollbarWidth: 'none' }}>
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
            <div className="relative export-dropdown">
              <button
                className="inline-flex items-center justify-center gap-2 rounded-full bg-[#083F4B] text-white px-4 py-2 text-sm hover:opacity-95"
                onClick={() => setExportDropdownOpen(!exportDropdownOpen)}
              >
                <GoDownload className="text-base" aria-hidden="true" />
                {t('exportButton')}
                <ChevronDown className="w-4 h-4" />
              </button>
              {exportDropdownOpen && (
                <div className="absolute right-0 top-full mt-1 bg-white border border-gray-200 rounded-md shadow-lg z-10 min-w-[200px]">
                  <button
                    className="w-full text-left px-4 py-2 text-sm hover:bg-gray-50 flex items-center gap-2"
                    onClick={async () => {
                      if (!chatId) return;
                      setExportDropdownOpen(false);
                      setLoading(true);
                      try {
                        await exportMessages({
                          session_id: String(chatId),
                          adminEmail: adminEmail,
                          lang: langCode,
                          fileName: `${filePrefix}messages_export.xlsx`,
                        });
                      } finally {
                        setLoading(false);
                      }
                    }}
                  >
                    <GoDownload className="text-base" />
                    {t('exportAllMessages')}
                  </button>
                  <button
                    className="w-full text-left px-4 py-2 text-sm hover:bg-gray-50 flex items-center gap-2"
                    onClick={async () => {
                      if (!chatId) return;
                      setExportDropdownOpen(false);
                      setLoading(true);
                      try {
                        await exportFailedMessagesBySession({
                          session_id: String(chatId),
                          adminEmail: adminEmail,
                          lang: langCode,
                          fileName: `${filePrefix}failed_messages_export.xlsx`,
                        });
                      } finally {
                        setLoading(false);
                      }
                    }}
                  >
                    <GoDownload className="text-base" />
                    {t('exportFailedMessages')}
                  </button>
                </div>
              )}
            </div>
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
            noDataText={t("noDataAvailable")}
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


