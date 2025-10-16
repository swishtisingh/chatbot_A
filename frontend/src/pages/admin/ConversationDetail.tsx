import React from "react";
import { useNavigate, useParams } from "react-router-dom";

export default function ConversationDetail() {
  const navigate = useNavigate();
  const { chatId } = useParams();

  return (
    <div className="rounded-2xl border border-gray-200 bg-white p-6">
      <div className="flex items-center justify-between mb-4">
        <button onClick={() => navigate(-1)} className="text-[#083F4B] hover:underline">← Back</button>
        <div className="text-sm px-3 py-1 rounded-full bg-sky-50 text-[#083F4B]">Chat ID: #{chatId}</div>
      </div>

      <div className="rounded-xl overflow-hidden border border-gray-200">
        <div className="bg-blue-50 px-6 py-3 font-semibold">Conversation Detail</div>
        <div className="divide-y">
          {/* Placeholder rows - replace with real messages if API available */}
          {[...Array(8)].map((_, i) => (
            <div key={i} className="grid grid-cols-12 gap-4 px-6 py-4">
              <div className="col-span-7 text-[#01162D]">Sample message {i + 1}</div>
              <div className="col-span-3 text-[#01162D]">Helpful Answer</div>
              <div className="col-span-2"><span className="inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm ring-1 bg-emerald-50 text-emerald-700 ring-emerald-200">● Success</span></div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}


