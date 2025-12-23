import React, { useEffect, useState } from "react";
import CustomDropdown from "./components/CustomDropdown";
import DataTable from "./components/DataTable";
import DatePicker from "react-datepicker";
import "react-datepicker/dist/react-datepicker.css";
import { FaRegCalendarAlt, FaThumbsUp, FaThumbsDown } from "react-icons/fa";
import { GoDownload } from "react-icons/go";
import { ChevronDown } from "lucide-react";
import { getAllChats, exportSessionsAdmin2, exportFailedSessions, exportFailedMessages } from "../../services/adminDashboardService";
import Loader from "./components/Loader";
import { useSafeNavigate } from "@/components/SafeNavLink";
import { useTranslation } from "@/utils/translations";
import { getAdminEmail } from "@/utils/sessionStorage";
import { useAdminLanguage } from "../../contexts/AdminLanguageContext";
// ---- Server data ----
type ChatRow = { id: string | number; title: string; positiveRating: number; negativeRating: number; date: string; dateSort: number; failedMessageCount: number };

// ---- Helpers ----
function RatingDisplay({ positiveRating, negativeRating }: { positiveRating: number; negativeRating: number }) {
  return (
    <div className="flex items-center justify-center gap-4">
      <div className="flex items-center gap-1">
        <FaThumbsUp className="text-green-600" />
        <span className="text-gray-700">{positiveRating}</span>
      </div>
      <div className="flex items-center gap-1">
        <FaThumbsDown className="text-red-600" />
        <span className="text-gray-700 font-medium">{negativeRating}</span>
      </div>
    </div>
  );
}

function ActionButton() {
  return (
    <button className="flex items-center justify-center w-8 h-8 text-gray-600 hover:text-gray-800 hover:bg-gray-100 rounded">
      <GoDownload className="text-base text-gray-700 font-medium" aria-hidden="true" />
    </button>
  );
}

export default function Conversations() {
  const [langDropdownOpen, setLangDropdownOpen] = useState(false);
  const [exportDropdownOpen, setExportDropdownOpen] = useState(false);
  const navigate = useSafeNavigate();
  const { selectedLanguage } = useAdminLanguage();
  const { t } = useTranslation(selectedLanguage);
  const langCode = selectedLanguage === "Japanese" ? "ja" : "en";

  const LANGUAGES = [
    { value: "all", label: t('all') },
    { value: "en", label: t('english') },
    { value: "ja", label: t('japanese') },
  ];
  
  // Get admin email from sessionStorage
  const adminEmail = getAdminEmail();

  // Initialize filters from sessionStorage or defaults
  const [filters, setFilters] = useState(() => {
    const savedFilters = sessionStorage.getItem('conversationsFilters');
    if (savedFilters) {
      try {
        return JSON.parse(savedFilters);
      } catch (e) {
        return {
          userId: "",
          fromDate: "",
          toDate: "",
          lang: "all",
        };
      }
    }
    return {
      userId: "",
      fromDate: "",
      toDate: "",
      lang: "all",
    };
  });

  const [rows, setRows] = useState<ChatRow[]>([]);
  const [page, setPage] = useState(() => {
    const savedPage = sessionStorage.getItem('conversationsPage');
    return savedPage ? parseInt(savedPage, 10) : 1;
  });
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(false);
  const [filterError, setFilterError] = useState("");

  // Save filters to sessionStorage whenever they change
  useEffect(() => {
    sessionStorage.setItem('conversationsFilters', JSON.stringify(filters));
  }, [filters]);

  // Save page to sessionStorage whenever it changes
  useEffect(() => {
    sessionStorage.setItem('conversationsPage', String(page));
  }, [page]);

  // Update error message when language changes
  useEffect(() => {
    if (filterError) {
      const newError = validateDates();
      if (newError) {
        setFilterError(newError);
      }
    }
  }, [selectedLanguage]);

  // Columns need access to navigate, so define inside component
  const conversationColumns = [
    {
      key: "title",
      header: t("chatTitle"),
      width: "min-w-[200px]",
      render: (row: any) => (
          <button
          className="text-left text-blue-600 hover:text-blue-800 no-underline font-medium"
          onClick={() => {
            sessionStorage.setItem(`conversationTitle_${row.id}`, row.title || "");
            navigate(`/admin/conversations/${row.id}`, { state: { title: row.title } });
          }}
          >
          {/* {console.log(row)} */}
          {row.title}
        </button>
      ),
      sortValue: (row: any) => row.title.toLowerCase(),
    },
    {
      key: "date",
      header: t("date"),
      width: "min-w-[120px]",
      align: "text-left",
      render: (row: any) => (
        <span className="text-gray-700 font-medium">{row.date}</span>
      ),
      sortValue: (row: any) => row.dateSort,
    },
    {
      key: "positiveRating",
      header: t("positiveRatings"),
      width: "min-w-[140px]",
      align: "text-left",
      render: (row: any) => (
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
        {row.positiveRating !== 0 ? (
          <>
            <FaThumbsUp style={{ color: 'green', fontSize: '20px' }} />
            <span style={{ color: '#374151', fontWeight: 500, fontSize: '16px' }}>
              {row.positiveRating}
            </span>
          </>
        ) : (
          <span style={{ color: '#374151', fontWeight: 500, fontSize: '16px' }}>-</span>
        )}
      </div>
      ),
      sortValue: (row: any) => row.positiveRating,
    },
    {
      key: "negativeRating",
      header: t("negativeRating"),
      width: "min-w-[140px]",
      align: "text-left",
      render: (row: any) => (
      <div className="flex items-center space-x-2">
        {row.negativeRating !== 0 ? (
          <>
            <FaThumbsDown style={{ color: 'red', fontSize: '20px' }} />
            <span style={{ color: '#374151', fontWeight: 500, fontSize: '16px' }}>
              {row.negativeRating}
            </span>
          </>
        ) : (
          <span style={{ color: '#374151', fontWeight: 500, fontSize: '16px' }}>-</span>
        )}
      </div>

      ),
      sortValue: (row: any) => row.negativeRating,
    },
    {
      key: "failedMessageCount",
      header: t("failedMessages"),
      width: "min-w-[140px]",
      align: "text-left",
      render: (row: any) => (
        <div className="flex items-center space-x-2">
          {row.failedMessageCount !== 0 ? (
            <span style={{ color: '#374151', fontWeight: 500, fontSize: '16px' }}>
              {row.failedMessageCount}
            </span>
          ) : (
            <span style={{ color: '#374151', fontWeight: 500, fontSize: '16px' }}>-</span>
          )}
        </div>
      ),
      sortValue: (row: any) => row.failedMessageCount,
    }
    // {
    //   key: "action",
    //   header: "Action",
    //   width: "min-w-[100px]",
    //   align: "text-left",
    //   render: (row: any) => <ActionButton />,
    //   sortValue: (row: any) => "",
    // },
  ];

  // Helper to convert dd-MM-yyyy -> yyyy-MM-dd
  const toYmd = (d: string) => d ? d.split('-').reverse().join('-') : "";

  // Date validation
  const validateDates = (): string => {
    if (filters.fromDate && !filters.toDate) return t("selectDateTO");
    if (!filters.fromDate && filters.toDate) return t("selectDateFrom");
    if (filters.fromDate && filters.toDate) {
      const from = new Date(toYmd(filters.fromDate));
      const to = new Date(toYmd(filters.toDate));
      if (isNaN(from.getTime()) || isNaN(to.getTime())) return "Invalid date format.";
      if (from > to) return "From date cannot be after To date.";
    }
    return "";
  };

  // Reusable loader
  const loadChats = async (pageArg = page) => {
    let ignore = false;
    setLoading(true);
    try {
      const res = await getAllChats({
        page: pageArg,
        page_size: 20,
        adminEmail: adminEmail,
        user_id: filters.userId ? filters.userId : undefined,
        from_date: filters.fromDate ? toYmd(filters.fromDate) : undefined,
        to_date: filters.toDate ? toYmd(filters.toDate) : undefined,
        lang: filters.lang || "all",
      });
      if (ignore) return;
      const filtered = (res.data || []).filter((d: any) => {
        const normalized = typeof d?.title === "string" ? d.title.trim() : "";
        if (!normalized) return false;
        if (normalized.toLowerCase() === "new chat") return false;
        if (/^chat\s*#\s*undefined$/i.test(normalized)) return false;
        return true;
      });
      const mapped: ChatRow[] = filtered.map((d: any) => {
        const normalizedTitle = (typeof d?.title === "string" ? d.title.trim() : "");
        return {
        id: d.session_id,
        title: normalizedTitle,
        positiveRating: Number(d.positive_feedback ?? 0),
        negativeRating: Number(d.negative_feedback ?? 0),
        date: d.session_date ? new Date(d.session_date).toLocaleDateString('en-GB') : '',
        dateSort: d.session_date ? new Date(d.session_date).getTime() : 0,
        failedMessageCount: Number(d.failed_message_count ?? 0),
        };
      });
      setRows(mapped);
      setTotalPages(res.total_pages || 1);
    } finally {
      setLoading(false);
    }
    return () => { ignore = true; };
  };

  // Initial and page changes
  useEffect(() => {
    loadChats(page);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page]);

  // Close export dropdown on outside click
  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (!(e.target as Element).closest('.export-dropdown')) {
        setExportDropdownOpen(false);
      }
    }
    if (exportDropdownOpen) {
      document.addEventListener('mousedown', handleClick);
      return () => document.removeEventListener('mousedown', handleClick);
    }
  }, [exportDropdownOpen]);

  // Clear filters when navigating to other sidebar tabs (not conversation details)
  useEffect(() => {
    return () => {
      // Check if we're navigating to conversation detail or other tabs
      const currentPath = window.location.pathname;
      // If navigating to conversation detail, keep the filters
      if (currentPath.includes('/admin/conversations/')) {
        return;
      }
      // Otherwise (navigating to dashboard, users, members, etc.), clear filters
      sessionStorage.removeItem('conversationsFilters');
      sessionStorage.removeItem('conversationsPage');
    };
  }, []);

  const resetFilters = async () => {
    // Reset filter state
    const defaultFilters = { userId: "", fromDate: "", toDate: "", lang: "all" };
    setFilters(defaultFilters);
    setFilterError("");
    setPage(1);

    // Clear saved filters from sessionStorage
    sessionStorage.removeItem('conversationsFilters');
    sessionStorage.removeItem('conversationsPage');

    // Reload data with reset filters directly
    setLoading(true);
    try {
      const res = await getAllChats({
        page: 1,
        page_size: 20,
        adminEmail: adminEmail,
        lang: "all",
      });
      const filtered = (res.data || []).filter((d: any) => {
        const normalized = typeof d?.title === "string" ? d.title.trim() : "";
        if (!normalized) return false;
        if (normalized.toLowerCase() === "new chat") return false;
        if (/^chat\s*#\s*undefined$/i.test(normalized)) return false;
        return true;
      });
      const mapped: ChatRow[] = filtered.map((d: any) => {
        const normalizedTitle = (typeof d?.title === "string" ? d.title.trim() : "");
        return {
          id: d.session_id,
          title: normalizedTitle,
          positiveRating: Number(d.positive_feedback ?? 0),
          negativeRating: Number(d.negative_feedback ?? 0),
          date: d.session_date ? new Date(d.session_date).toLocaleDateString('en-GB') : '',
          dateSort: d.session_date ? new Date(d.session_date).getTime() : 0,
          failedMessageCount: Number(d.failed_message_count ?? 0),
        };
      });
      setRows(mapped);
      setTotalPages(res.total_pages || 1);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="p-6 space-y-6 h-full overflow-y-auto bg-white rounded-lg relative" style={{ scrollbarWidth: 'none' }}>
      {/* Filters */}
      <div className="w-full rounded-lg border bg-white p-4">
        {/* Mobile Layout (vertical stack) */}
        <div className="lg:hidden space-y-4">
          {/* User ID Filter */}
          <div className="w-full">
            <label className="block text-sm font-medium text-gray-700 mb-2">
              {t("userIdFilter")}
            </label>
            <input
              type="text"
              placeholder= {t('EnteruserID')}
              value={filters.userId}
              onChange={(e) => setFilters({ ...filters, userId: e.target.value })}
              className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#1B8EA6] focus:border-transparent"
              aria-label="Filter by user ID"
            />
          </div>

          {/* Language Dropdown (Custom) */}
          <div className="w-full relative">
            <label className="block text-sm font-medium text-gray-700 mb-2">{t('LanguageHR')} </label>
            <button
              type="button"
              className="px-3 py-2 rounded-md border border-gray-300 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-[#1B8EA6] text-left w-full flex items-center justify-between"
              onClick={() => setLangDropdownOpen((open) => !open)}
            >
              <span>{LANGUAGES.find(l => l.value === filters.lang)?.label || t('all')}</span>
              <svg className="w-4 h-4 ml-2 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" /></svg>
            </button>
            <CustomDropdown
              open={langDropdownOpen}
              options={LANGUAGES}
              onSelect={val => { setFilters({ ...filters, lang: val }); setLangDropdownOpen(false); }}
              onClose={() => setLangDropdownOpen(false)}
            />
          </div>

          {/* Separator */}
          {/* <div className="flex items-center justify-center text-gray-500 text-xs font-medium">
            <div className="h-px flex-1 bg-gray-300" />
            <span className="mx-4 whitespace-nowrap">{t('or')} </span>
            <div className="h-px flex-1 bg-gray-300" />
          </div> */}

          {/* Date Range Filters */}
          <div className="w-full">
            <label className="block text-sm font-medium text-gray-700 mb-2">
              {t('DateRange')}
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="relative rounded-md border border-gray-300 focus-within:ring-2 focus-within:ring-[#1B8EA6] focus-within:border-transparent">
                <DatePicker
                  selected={filters.fromDate ? new Date(filters.fromDate.split('-').reverse().join('-')) : null}
                  onChange={(d: Date | null) => {
                    const v = d
                      ? `${String(d.getDate()).padStart(2, '0')}-${String(d.getMonth() + 1).padStart(2, '0')}-${d.getFullYear()}`
                      : "";
                    setFilters({ ...filters, fromDate: v });
                  }}
                  placeholderText={t("fromDate")}
                  dateFormat="dd-MM-yyyy"
                  className="w-full px-3 py-2 pr-8 text-sm bg-transparent outline-none border-none"
                  popperPlacement="bottom-start"
                  showPopperArrow={false}
                  autoComplete="off"
                  isClearable={false}
                  readOnly={false}
                />
                <span className="absolute right-1 top-1/2 -translate-y-1/2 text-gray-500 pointer-events-none z-10">
                  <FaRegCalendarAlt className="w-4 h-4" />
                </span>
              </div>

              <div className="relative rounded-md border border-gray-300 focus-within:ring-2 focus-within:ring-[#1B8EA6] focus-within:border-transparent">
                <DatePicker
                  selected={filters.toDate ? new Date(filters.toDate.split('-').reverse().join('-')) : null}
                  onChange={(d: Date | null) => {
                    const v = d
                      ? `${String(d.getDate()).padStart(2, '0')}-${String(d.getMonth() + 1).padStart(2, '0')}-${d.getFullYear()}`
                      : "";
                    setFilters({ ...filters, toDate: v });
                  }}
                  placeholderText={t("toDate")}
                  dateFormat="dd-MM-yyyy"
                  className="w-full px-3 py-2 pr-8 text-sm bg-transparent outline-none border-none"
                  popperPlacement="bottom-start"
                  showPopperArrow={false}
                  autoComplete="off"
                  isClearable={false}
                  readOnly={false}
                />
                <span className="absolute right-1 top-1/2 -translate-y-1/2 text-gray-500 pointer-events-none z-10">
                  <FaRegCalendarAlt className="w-4 h-4" />
                </span>
              </div>
            </div>
          </div>

          {/* Action Buttons */}
          <div className="flex flex-col sm:flex-row gap-3 pt-2">
            <button
              className="flex-1 sm:flex-none rounded-full bg-[#083F4B] text-white px-6 py-2 text-sm hover:opacity-95 transition-opacity"
              onClick={async () => {
                const v = validateDates();
                if (v) {
                  setFilterError(v);
                  return;
                }
                setFilterError("");
                await loadChats(1);
                setPage(1);
              }}
            >
              {t("filterConversations")}
            </button>
            <button
              onClick={resetFilters}
              className="flex-1 sm:flex-none rounded-full border border-gray-300 text-slate-700 px-6 py-2 text-sm hover:bg-gray-50 transition-colors"
            >
              {t("clearFilters")}
            </button>
          </div>
        </div>

        {/* Desktop Layout (single line) */}
        <div className="hidden lg:flex items-end gap-4">
          {/* User ID Filter */}
          <div className="flex-1">
            <label className="block text-sm font-medium text-gray-700 mb-2">
              {t("userIdFilter")}
            </label>
            <input
              type="text"
              placeholder={t('EnteruserID')}
              value={filters.userId}
              onChange={(e) => setFilters({ ...filters, userId: e.target.value })}
              className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#1B8EA6] focus:border-transparent"
              aria-label="Filter by user ID"
            />
          </div>

          {/* Language Dropdown (Custom) */}
          <div className="flex-1 relative">
            <label className="block text-sm font-medium text-gray-700 mb-2">{t('LanguageHR')}</label>
            <button
              type="button"
              className="px-3 py-2 rounded-md border border-gray-300 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-[#1B8EA6] text-left w-full flex items-center justify-between"
              onClick={() => setLangDropdownOpen((open) => !open)}
            >
              <span>{LANGUAGES.find(l => l.value === filters.lang)?.label || t('all')}</span>
              <svg className="w-4 h-4 ml-2 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" /></svg>
            </button>
            <CustomDropdown
              open={langDropdownOpen}
              options={LANGUAGES}
              onSelect={val => { setFilters({ ...filters, lang: val }); setLangDropdownOpen(false); }}
              onClose={() => setLangDropdownOpen(false)}
            />
          </div>

          {/* Separator */}
          {/* <div className="flex items-center justify-center text-gray-500 text-xs font-medium py-3">
            <div className="h-px w-8 bg-gray-300" />
            <span className="mx-2 whitespace-nowrap">OR</span>
            <div className="h-px w-8 bg-gray-300" />
          </div> */}

          {/* Date Range Filters */}
          <div className="flex-1">
            <label className="block text-sm font-medium text-gray-700 mb-2">
              {t('DateRange')}
            </label>
            <div className="flex gap-2">
              <div className="relative flex-1 rounded-md border border-gray-300 focus-within:ring-2 focus-within:ring-[#1B8EA6] focus-within:border-transparent">
                <DatePicker
                  selected={filters.fromDate ? new Date(filters.fromDate.split('-').reverse().join('-')) : null}
                  onChange={(d: Date | null) => {
                    const v = d
                      ? `${String(d.getDate()).padStart(2, '0')}-${String(d.getMonth() + 1).padStart(2, '0')}-${d.getFullYear()}`
                      : "";
                    setFilters({ ...filters, fromDate: v });
                  }}
                  placeholderText={t("fromDate")}
                  dateFormat="dd-MM-yyyy"
                  className="w-full px-3 py-2 pr-8 text-sm bg-transparent outline-none border-none"
                  popperPlacement="bottom-start"
                  showPopperArrow={false}
                  autoComplete="off"
                  isClearable={false}
                  readOnly={false}
                />
                <span className="absolute right-1 top-1/2 -translate-y-1/2 text-gray-500 pointer-events-none z-10">
                  <FaRegCalendarAlt className="w-4 h-4" />
                </span>
              </div>

              <div className="relative flex-1 rounded-md border border-gray-300 focus-within:ring-2 focus-within:ring-[#1B8EA6] focus-within:border-transparent">
                <DatePicker
                  selected={filters.toDate ? new Date(filters.toDate.split('-').reverse().join('-')) : null}
                  onChange={(d: Date | null) => {
                    const v = d
                      ? `${String(d.getDate()).padStart(2, '0')}-${String(d.getMonth() + 1).padStart(2, '0')}-${d.getFullYear()}`
                      : "";
                    setFilters({ ...filters, toDate: v });
                  }}
                  placeholderText={t("toDate")}
                  dateFormat="dd-MM-yyyy"
                  className="w-full px-3 py-2 pr-8 text-sm bg-transparent outline-none border-none"
                  popperPlacement="bottom-start"
                  showPopperArrow={false}
                  autoComplete="off"
                  isClearable={false}
                  readOnly={false}
                />
                <span className="absolute right-1 top-1/2 -translate-y-1/2 text-gray-500 pointer-events-none z-10">
                  <FaRegCalendarAlt className="w-4 h-4" />
                </span>
              </div>
            </div>
          </div>

          {/* Action Buttons */}
          <div className="flex gap-3">
            <button
              className="rounded-full bg-[#083F4B] text-white px-6 py-2 text-sm hover:opacity-95 transition-opacity"
              onClick={async () => {
                const v = validateDates();
                if (v) {
                  setFilterError(v);
                  return;
                }
                setFilterError("");
                await loadChats(1);
                setPage(1);
              }}
            >
              {t("filterConversations")}
            </button>
            <button
              onClick={resetFilters}
              className="rounded-full border border-gray-300 text-slate-700 px-6 py-2 text-sm hover:bg-gray-50 transition-colors"
            >
              {t("clearFilters")}
            </button>
          </div>
        </div>
      </div>

      {/* Error message below all filters */}
      {filterError && (
        <div className="mt-2 text-sm text-red-600">{filterError}</div>
      )}

      {/* Conversations List */}
      <div className="rounded-xl border border-gray-200 bg-white shadow-sm">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between px-6 py-4 border-b border-gray-200">
          <h3 className="text-2xl font-semibold text-gray-900">{t('Chats')} </h3>
          <div className="flex items-center gap-3">
            <div className="relative export-dropdown">
              <button
                className="inline-flex items-center gap-2 rounded-full bg-[#083F4B] text-white px-4 py-2 text-sm hover:opacity-95 disabled:opacity-50 disabled:cursor-not-allowed"
                disabled={rows.length === 0}
                onClick={() => setExportDropdownOpen(!exportDropdownOpen)}
              >
                <GoDownload className="text-base" aria-hidden="true" />
                {t("exportButton")}
                <ChevronDown className="w-4 h-4" />
              </button>
              {exportDropdownOpen && (
                <div className="absolute right-0 top-full mt-1 bg-white border border-gray-200 rounded-md shadow-lg z-10 min-w-[200px]">
                  <button
                    className="w-full text-left px-4 py-2 text-sm hover:bg-gray-50 flex items-center gap-2"
                    onClick={async () => {
                      setExportDropdownOpen(false);
                      setLoading(true);
                      try {
                        const userIdRaw = (filters.userId || "").trim();
                        const userIdPrefix = userIdRaw ? userIdRaw.split("@")[0] : "";
                        const langSuffix = filters.lang === "en" || filters.lang === "ja" ? `_${filters.lang}` : "";
                        const dateSuffix = filters.fromDate && filters.toDate
                          ? `_${filters.fromDate}_to_${filters.toDate}`
                          : "";
                        const downloadName = `All_Chats${userIdPrefix ? `_${userIdPrefix}` : ""}${langSuffix}${dateSuffix}.xlsx`;
                        await exportSessionsAdmin2({
                          adminEmail: adminEmail,
                          user_id: filters.userId || undefined,
                          lang: filters.lang !== 'all' ? filters.lang : undefined,
                          from_date: filters.fromDate ? toYmd(filters.fromDate) : undefined,
                          to_date: filters.toDate ? toYmd(filters.toDate) : undefined,
                          fileName: downloadName,
                        });
                      } finally {
                        setLoading(false);
                      }
                    }}
                  >
                    <GoDownload className="text-base" />
                    {t("exportAllConversations")}
                  </button>
                  <button
                    className="w-full text-left px-4 py-2 text-sm hover:bg-gray-50 flex items-center gap-2"
                    onClick={async () => {
                      setExportDropdownOpen(false);
                      setLoading(true);
                      try {
                        const userIdRaw = (filters.userId || "").trim();
                        const userIdPrefix = userIdRaw ? userIdRaw.split("@")[0] : "";
                        const langSuffix = filters.lang === "en" || filters.lang === "ja" ? `_${filters.lang}` : "";
                        const dateSuffix = filters.fromDate && filters.toDate
                          ? `_${filters.fromDate}_to_${filters.toDate}`
                          : "";
                        const downloadName = `Failed_Chats${userIdPrefix ? `_${userIdPrefix}` : ""}${langSuffix}${dateSuffix}.xlsx`;
                        await exportFailedSessions({
                          adminEmail: adminEmail,
                          user_id: filters.userId || undefined,
                          lang: filters.lang !== 'all' ? filters.lang : undefined,
                          from_date: filters.fromDate ? toYmd(filters.fromDate) : undefined,
                          to_date: filters.toDate ? toYmd(filters.toDate) : undefined,
                          fileName: downloadName,
                        });
                      } finally {
                        setLoading(false);
                      }
                    }}
                  >
                    <GoDownload className="text-base" />
                    {t("exportFailedSessions")}
                  </button>
                  {/* <button
                    className="w-full text-left px-4 py-2 text-sm hover:bg-gray-50 flex items-center gap-2"
                    onClick={async () => {
                      setExportDropdownOpen(false);
                      setLoading(true);
                      try {
                        const nameParts = [
                          "failed_messages",
                          filters.userId ? `uid_${filters.userId}` : undefined,
                          filters.lang && filters.lang !== 'all' ? `lang_${filters.lang}` : undefined,
                          filters.fromDate ? `from_${filters.fromDate}` : undefined,
                          filters.toDate ? `to_${filters.toDate}` : undefined,
                          langCode,
                        ].filter(Boolean);
                        const downloadName = `${nameParts.join("_") || "failed_messages"}.xlsx`;
                        await exportFailedMessages({
                          adminEmail: adminEmail,
                          user_id: filters.userId || undefined,
                          lang: filters.lang !== 'all' ? filters.lang : undefined,
                          from_date: filters.fromDate ? toYmd(filters.fromDate) : undefined,
                          to_date: filters.toDate ? toYmd(filters.toDate) : undefined,
                          fileName: downloadName,
                        });
                      } finally {
                        setLoading(false);
                      }
                    }}
                  >
                    <GoDownload className="text-base" />
                    {t("exportFailedMessages")}
                  </button> */}
                </div>
              )}
            </div>
          </div>
        </div>

        <div className="overflow-x-auto">
          <DataTable
            columns={conversationColumns}
            rows={rows}
            initialSort={{ key: "date", dir: "desc" }}
            defaultPageSize={20}
            noDataText={t("noDataAvailable")}
              onExport={() => {}}
            pageSizeOptions={[8, 16, 24]}
            page={page}
            setPage={setPage}
            totalPages={totalPages}
          />
        </div>
      </div>
      {loading && (
        <div className="absolute inset-0 flex items-center justify-center bg-white/60 z-50">
          <Loader />
        </div>
      )}
    </div>
  );
}

