import React from "react";

const queries = [
  { label: "Best practices for conducting virtual interviews", value: 80 },
  { label: "Best practices for conducting face to face interviews", value: 60 },
  { label: "Tips for creating an engaging online portfolio", value: 45 },
  { label: "Using collaboration tools to enhance remote teamwork", value: 40 },
  { label: "Strategies for effective virtual networking", value: 30 },
  { label: "Crafting a compelling virtual brand presence", value: 20 },
];

export default function QuestionsList() {
  return (
    <div className="rounded-xl bg-white border border-gray-200 shadow-sm p-4">
      <div className="flex items-center justify-between mb-4">
        <div className="text-lg font-semibold">Most Asked Queries</div>
        <button className="rounded-md border border-gray-200 px-3 py-1 text-sm text-gray-600 hover:bg-gray-50" aria-label="download">
          ⬇️
        </button>
      </div>

      <ul className="space-y-4">
        {queries.map((q) => (
          <li key={q.label} className="space-y-1">
            <div className="text-sm text-gray-700">{q.label}</div>
            <div className="flex items-center gap-3">
              <div className="h-2 flex-1 rounded-full bg-[#ECF8FB]">
                <div className="h-2 rounded-full bg-[#1B8EA6]" style={{ width: `${q.value}%` }} />
              </div>
              <span className="text-sm text-gray-600 w-8 text-right">{q.value}</span>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
