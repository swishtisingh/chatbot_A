import React from "react";
import { FaUsers, FaUserCheck, FaUserTimes, FaUserPlus } from "react-icons/fa";
import KpiGrid, { KpiItem } from "./components/KpiGrid"; // ← adjust if your path differs
import DataTable from "./components/DataTable"; // reusable table

// ----- inline demo data (replace with API later) -----
const userKpis = [
  { title: "Total Users", value: "15K", icon: <FaUsers color="#1B8EA6" /> },
  { title: "Active Users", value: "12K", icon: <FaUserCheck color="#1B8EA6" /> },
  { title: "Inactive Users", value: "2K", icon: <FaUserTimes color="#1B8EA6" /> },
  { title: "New Users", value: "1K", icon: <FaUserPlus color="#1B8EA6" />}
];

const usersRows = [
  { id: "12345", name: "Jake Thompson", conversations: 30, status: "Active", avatar: "https://i.pravatar.cc/48?img=1" },
  { id: "12346", name: "Gina Patel", conversations: 20, status: "Inactive", avatar: "https://i.pravatar.cc/48?img=2" },
  { id: "12347", name: "Alice Johnson", conversations: 15, status: "New", avatar: "https://i.pravatar.cc/48?img=3" },
  { id: "12348", name: "David Kim", conversations: 10, status: "New", avatar: "https://i.pravatar.cc/48?img=4" },
  { id: "12349", name: "Noah Wilson", conversations: 14, status: "Active", avatar: "https://i.pravatar.cc/48?img=5" },
  { id: "12350", name: "Quinn Brown", conversations: 17, status: "Active", avatar: "https://i.pravatar.cc/48?img=6" },
];

// small shared badge (kept here per your ask)
function StatusBadge({ status }) {
  const styles = {
    Active: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    Inactive: "bg-gray-100 text-gray-600 ring-gray-200",
    New: "bg-amber-50 text-amber-700 ring-amber-200",
  };
  const dot = {
    Active: "bg-emerald-500",
    Inactive: "bg-gray-400",
    New: "bg-amber-400",
  };
  return (
    <span className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm ring-1 ${styles[status] || styles.Active}`}>
      <span className={`h-2 w-2 rounded-full ${dot[status] || dot.Active}`} />
      {status}
    </span>
  );
}

// dynamic columns for the table (kept here)
const usersColumns = [
  {
    key: "name",
    header: "Profile",
    width: "min-w-[240px]",
    render: (row) => (
      <div className="flex items-center gap-3">
        <img src={row.avatar} alt={row.name} className="h-9 w-9 rounded-full object-cover" />
        <span className="text-[15px] font-medium text-gray-800">{row.name}</span>
      </div>
    ),
    sortValue: (row) => row.name.toLowerCase(),
  },
  {
    key: "id",
    header: "User ID",
    width: "min-w-[140px]",
    render: (row) => <span className="text-gray-700">#{row.id}</span>,
    sortValue: (row) => row.id,
  },
  {
    key: "conversations",
    header: "Conversations",
    width: "min-w-[140px]",
    render: (row) => <span className="text-gray-900 font-medium">{row.conversations}</span>,
    sortValue: (row) => row.conversations,
    align: "text-left",
  },
  {
    key: "status",
    header: "Status",
    width: "min-w-[140px]",
    render: (row) => <StatusBadge status={row.status} />,
    sortValue: (row) => row.status,
  },
];

// icons for KPI cards (kept here)
const ICONS = {
  users: <FaUsers className="text-[#1B8EA6]" />,
  active: <FaUserCheck className="text-[#1B8EA6]" />,
  inactive: <FaUserTimes className="text-[#1B8EA6]" />,
  new: <FaUserPlus className="text-[#1B8EA6]" />,
};

export default function Users() {
  return (
    <div className="bg-white p-4 space-y-6 h-full overflow-y-auto bg-[#F6F8F9]" style={{ scrollbarWidth: 'none' }}>
      {/* Title */}
      <h2 className="text-2xl font-semibold">Users</h2>

      {/* KPI row */}
    <div>
      <KpiGrid items={userKpis} />
    </div>

      {/* Users list card with toolbar like the design */}
      <div className="rounded-xl border border-gray-200 bg-white">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between px-6 py-4 border-b border-gray-200">
          <h3 className="text-xl font-semibold">Users List</h3>
          <div className="flex items-center gap-3">
            <button className="inline-flex items-center gap-2 rounded-full bg-[#083F4B] text-white px-4 py-2 text-sm hover:opacity-95">
              <span className="text-base leading-none">↧</span> Export
            </button>
            <div className="relative">
              <select className="appearance-none pr-9 pl-4 py-2 rounded-full border border-gray-300 text-sm text-slate-700">
                <option>Sort By</option>
                <option value="name">Name</option>
                <option value="id">User ID</option>
                <option value="conversations">Conversations</option>
                <option value="status">Status</option>
              </select>
              <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-500">˅</span>
            </div>
          </div>
        </div>

        {/* Reusable table */}
        <div className="p-4">
          <DataTable
            columns={usersColumns}
            rows={usersRows}
            initialSort={{ key: "name", dir: "asc" }}
            defaultPageSize={6}
            onExport={() => {}}
          />
        </div>
      </div>
    </div>
  );
}
