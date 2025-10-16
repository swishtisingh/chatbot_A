import React from "react";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { getAllMessages, exportMessages } from "../../services/adminDashboardService";
import Loader from "./components/Loader";
import DataTable from "./components/DataTable";
import { GoDownload } from "react-icons/go";
import { ChevronDown } from "lucide-react";

export default function ConversationDetail() {
  const navigate = useNavigate();
  const { chatId } = useParams();
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState<Array<{ message_text: string; comments: string | null; is_failed: number }>>([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);

  useEffect(() => {
    let ignore = false;
    async function load() {
      if (!chatId) return;
      setLoading(true);
      try {
        const res = await getAllMessages({ chat_id: String(chatId), page, page_size: 10, adminEmail: 'admin1@example.com' });
        if (ignore) return;
        setMessages(res.data || []);
        setTotalPages(res.total_pages || 1);
      } finally {
        setLoading(false);
      }
    }
    load();
    return () => { ignore = true; };
  }, [chatId, page]);

  // Table columns (Conversation, Remarks, Status)
  const columns = [
    {
      key: 'conversation',
      header: 'Conversation',
      width: 'min-w-[420px]'
    },
    {
      key: 'remarks',
      header: 'Remarks',
      width: 'min-w-[260px]'
    },
    {
      key: 'status',
      header: 'Status',
      width: 'min-w-[140px]',
      align: 'text-left',
      sortValue: (row: any) => (row._is_failed ? 0 : 1),
      render: (row: any) => (
        <span className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm ring-1 ${row._is_failed ? 'bg-red-50 text-red-700 ring-red-200' : 'bg-emerald-50 text-emerald-700 ring-emerald-200'}`}>
          <span className={`inline-block h-2 w-2 rounded-full ${row._is_failed ? 'bg-red-500' : 'bg-emerald-500'}`} />
          {row._is_failed ? 'Failed' : 'Success'}
        </span>
      )
    }
  ];

  // Map API messages to table rows
  const rows = messages.map((m, idx) => ({
    id: idx,
    conversation: m.message_text,
    remarks: m.comments || (m.is_failed ? 'Answer not relatable' : 'Helpful Answer'),
    status: m.is_failed ? 'Failed' : 'Success',
    _is_failed: m.is_failed,
  }));

  return (
    <div className="p-6 bg-white space-y-6 h-full overflow-y-auto bg-[#F6F8F9] rounded-lg" style={{ scrollbarWidth: 'none' }}>
      <div className="border border-gray-200 bg-white relative rounded-2xl">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between px-6 py-4 border-b border-gray-200">
          <div className="flex items-center gap-3">
            <button onClick={() => navigate(-1)} className="text-[#083F4B] hover:underline">←</button>
            <h3 className="text-xl font-semibold">Conversation Detail</h3>
            <div className="text-sm px-3 py-1 rounded-full bg-sky-50 text-[#083F4B]">Chat ID: #{chatId}</div>
          </div>
          <div className="flex items-center gap-3">
            <button
              className="inline-flex items-center gap-2 rounded-full bg-[#083F4B] text-white px-4 py-2 text-sm hover:opacity-95"
              onClick={async () => {
                if (!chatId) return;
                setLoading(true);
                try {
                  await exportMessages({ session_id: String(chatId), adminEmail: 'admin1@example.com' });
                } finally {
                  setLoading(false);
                }
              }}
            >
              <GoDownload className="text-base" aria-hidden="true" />
              Export
            </button>
            <button className="inline-flex items-center gap-2 rounded-full border border-gray-200 text-slate-700 px-4 py-2 text-sm hover:bg-gray-50">
              Sort By <ChevronDown className="w-4 h-4" />
            </button>
          </div>
        </div>
        <div>
          <DataTable
            columns={columns}
            rows={rows}
            initialSort={{ key: 'conversation', dir: 'asc' }}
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


