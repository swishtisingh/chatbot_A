// src/features/members/Members.tsx
import React from "react";
import DataTable from "./components/DataTable";

type Member = {
  id: string;
  name: string;
  email: string;
  avatar: string;
};

// ---- Demo rows (swap with API later) ----
const members: Member[] = [
  { id: "1", name: "Michael Smith", email: "michael.smith@gmail.com", avatar: "https://i.pravatar.cc/48?img=11" },
  { id: "2", name: "Alice Johnson", email: "Alice.Johnson@gmail.com", avatar: "https://i.pravatar.cc/48?img=12" },
  { id: "3", name: "Emily Davis", email: "emily.davis@gmail.com", avatar: "https://i.pravatar.cc/48?img=13" },
  { id: "4", name: "David Brown", email: "david.brown@gmail.com", avatar: "https://i.pravatar.cc/48?img=14" },
  { id: "5", name: "Sophia Wilson", email: "sophia.wilson@gmail.com", avatar: "https://i.pravatar.cc/48?img=15" },
  { id: "6", name: "Olivia Anderson", email: "olivia.anderson@gmail.com", avatar: "https://i.pravatar.cc/48?img=16" },
  { id: "7", name: "Ava Martinez", email: "ava.martinez@gmail.com", avatar: "https://i.pravatar.cc/48?img=17" },
  { id: "8", name: "Liam Thomas", email: "liam.thomas@gmail.com", avatar: "https://i.pravatar.cc/48?img=18" },
  { id: "9", name: "James Taylor", email: "james.taylor@gmail.com", avatar: "https://i.pravatar.cc/48?img=19" },
];

const columns = [
  {
    key: "name",
    header: "Member’s Name",
    width: "min-w-[240px]",
    render: (row: Member) => (
      <div className="flex items-center gap-3">
        <img src={row.avatar} alt={row.name} className="h-9 w-9 rounded-full object-cover" />
        <span className="text-[15px] font-medium text-gray-800">{row.name}</span>
      </div>
    ),
    sortValue: (row: Member) => row.name.toLowerCase(),
  },
  {
    key: "email",
    header: "Email ID",
    width: "min-w-[280px]",
    render: (row: Member) => (
      <a href={`mailto:${row.email}`} className="text-gray-800 hover:underline">
        {row.email}
      </a>
    ),
    sortValue: (row: Member) => row.email.toLowerCase(),
  },
  {
    key: "action",
    header: "Action",
    width: "min-w-[120px]",
    align: "text-right",
    render: (_row: Member) => (
      <button
        type="button"
        className="inline-flex h-9 w-9 items-center justify-center rounded-full text-[#0A3F49] hover:bg-gray-100"
        aria-label="Actions"
        title="Actions"
      >
        ⋮
      </button>
    ),
    sortValue: () => "", // not sortable
  },
];

export default function Members() {
  return (
    <div className="p-4 h-full overflow-y-auto bg-[#F6F8F9]">
      <div className="rounded-2xl border border-gray-200 bg-white">
        {/* Header row */}
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between px-6 py-5">
          <h2 className="text-2xl font-semibold">Members</h2>
          <button
            type="button"
            className="inline-flex items-center gap-2 rounded-full bg-[#083F4B] text-white px-5 py-2.5 text-sm hover:opacity-95"
          >
            <span className="text-base leading-none">＋</span> Add New Member
          </button>
        </div>

        {/* Table */}
        <div className="px-4 pb-6">
          <DataTable
            columns={columns}
            rows={members}
            initialSort={{ key: "name", dir: "asc" }}
            defaultPageSize={8}
          />
        </div>
      </div>
    </div>
  );
}
