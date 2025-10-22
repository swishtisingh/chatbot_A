import React, { useEffect, useState } from "react";
import DataTable from "./components/DataTable";
import DatePicker from "react-datepicker";
import "react-datepicker/dist/react-datepicker.css";
import { FaRegCalendarAlt, FaThumbsUp, FaThumbsDown } from "react-icons/fa";
import { GoDownload } from "react-icons/go";
import { getAllChats, exportSessionsAdmin2 } from "../../services/adminDashboardService";
import Loader from "./components/Loader";
import { useSafeNavigate } from "@/components/SafeNavLink";
import { useTranslation } from "@/utils/translations";
import { useAdminLanguage } from "../../contexts/AdminLanguageContext";
// ---- Server data ----
type ChatRow = { id: string | number; title: string; positiveRating: number; negativeRating: number; date: string };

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
  const navigate = useSafeNavigate();
  const { selectedLanguage } = useAdminLanguage();
  const { t } = useTranslation(selectedLanguage);
  const [filters, setFilters] = useState({
    userId: "",
    fromDate: "",
    toDate: "",
  });
  const [rows, setRows] = useState<ChatRow[]>([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(false);
  const [filterError, setFilterError] = useState("");
  
  // Columns need access to navigate, so define inside component
  const conversationColumns = [
    {
      key: "title",
      header: t("chatTitle"),
      width: "min-w-[300px]",
      render: (row: any) => (
        <button
          className="text-left text-blue-600 hover:text-blue-800 no-underline font-medium"
          onClick={() => navigate(`/admin/conversations/${row.id}`)}
        >
          {console.log(row)}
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
      sortValue: (row: any) => row.date,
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
    if (filters.fromDate && !filters.toDate) return "Please select To date as well.";
    if (!filters.fromDate && filters.toDate) return "Please select From date as well.";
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
        page_size: 8,
        adminEmail: 'user10@example.com',
        user_id: filters.userId ? filters.userId : undefined,
        from_date: filters.fromDate ? toYmd(filters.fromDate) : undefined,
        to_date: filters.toDate ? toYmd(filters.toDate) : undefined,
      });
      if (ignore) return;
      const mapped: ChatRow[] = (res.data || []).map((d: any) => ({
        id: d.session_id,
        title: d.title ?? `Chat #${d.id}`,
        positiveRating: Number(d.positive_feedback ?? 0),
        negativeRating: Number(d.negative_feedback ?? 0),
        date: d.session_date ? new Date(d.session_date).toLocaleDateString('en-GB') : '',
      }));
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

  const resetFilters = () => {
    setFilters({ userId: "", fromDate: "", toDate: "" });
    setFilterError("");
  };

  return (
    <div className="p-6 space-y-6 h-full overflow-y-auto bg-white rounded-lg relative" style={{ scrollbarWidth: 'none' }}>
      {/* Filters */}
      <div className="w-full rounded-lg border bg-white p-4 flex flex-col md:flex-row md:flex-wrap lg:flex-nowrap md:items-end md:gap-4 gap-6">
      {/* LEFT: User ID */}
    <div className="flex-1">
      <input
        type="text"
        placeholder="Enter user ID"
        value={filters.userId}
        onChange={(e) => setFilters({ ...filters, userId: e.target.value })}
        className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#1B8EA6]"
        aria-label="Filter by user ID"
      />
    </div>

  {/* SEPARATOR: horizontal on mobile, vertical on md+ */}
  {/* Mobile: horizontal */}
  <div className="md:hidden flex items-center gap-2 w-full justify-center text-gray-500 text-xs font-medium">
    <div className="h-px flex-1 bg-gray-300" />
    <span className="whitespace-nowrap">OR</span>
    <div className="h-px flex-1 bg-gray-300" />
  </div>
  {/* Desktop: vertical */}
<div className="hidden md:flex items-center justify-center text-gray-500 text-xs font-medium py-3">
  <div className="h-px w-8 bg-gray-300" />
  <span className="mx-2 whitespace-nowrap">OR</span>
  <div className="h-px w-8 bg-gray-300" />
</div>


  {/* RIGHT: Date range */}
  <div className="flex-1 grid grid-cols-1 sm:grid-cols-2 gap-4">
    <div className="relative w-full rounded-md border border-gray-300 px-3 py-2 pr-12 focus-within:ring-2 focus-within:ring-[#1B8EA6]">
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
        className="w-full bg-transparent outline-none text-base md:text-sm"
        popperPlacement="bottom-start"
      />
      <span className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-500 cursor-pointer">
        <FaRegCalendarAlt
          onClick={(e) => {
            const input = (e.target as Element).closest("div")?.querySelector("input");
            if (input) input.focus();
          }}
        />
      </span>
    </div>

    <div className="relative w-full rounded-md border border-gray-300 px-3 py-2 pr-12 focus-within:ring-2 focus-within:ring-[#1B8EA6]">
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
        className="w-full bg-transparent outline-none text-base md:text-sm"
        popperPlacement="bottom-start"
      />
      <span className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-500 cursor-pointer">
        <FaRegCalendarAlt
          onClick={(e) => {
            const input = (e.target as Element).closest("div")?.querySelector("input");
            if (input) input.focus();
          }}
        />
      </span>
    </div>
   </div>

   <div className="flex gap-3 mt-4">
    <button
      className="rounded-full bg-[#083F4B] text-white px-6 py-2 text-sm hover:opacity-95"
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
      className="rounded-full border border-gray-300 text-slate-700 px-6 py-2 text-sm hover:bg-gray-50"
    >
      {t("clearFilters")}
    </button>
  </div>
      </div>

      {/* Error message below all filters */}
      {filterError && (
        <div className="mt-2 text-sm text-red-600">{filterError}</div>
      )}

      {/* Conversations List */}
      <div className="rounded-xl border border-gray-200 bg-white shadow-sm">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between px-6 py-4 border-b border-gray-200">
          <h3 className="text-2xl font-semibold text-gray-900">Chats</h3>
          <div className="flex items-center gap-3">
          <button
            className="inline-flex items-center gap-2 rounded-full bg-[#083F4B] text-white px-4 py-2 text-sm hover:opacity-95"
            onClick={async () => {
              setLoading(true);
              try {
                await exportSessionsAdmin2({ adminEmail: 'admin1@example.com' });
              } finally {
                setLoading(false);
              }
            }}
          >
            <GoDownload className="text-base" aria-hidden="true" />
            {t("export")}
          </button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <DataTable
            columns={conversationColumns}
            rows={rows}
            initialSort={{ key: "date", dir: "desc" }}
            defaultPageSize={8}
            onExport={async () => {
              setLoading(true);
              try {
                await exportSessionsAdmin2({ adminEmail: 'admin1@example.com' });
              } finally {
                setLoading(false);
              }
            }}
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

