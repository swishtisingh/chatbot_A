import React from "react";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  BarChart,
  Bar,
} from "recharts";
import KpiGrid from "./components/KpiGrid";
import { KpiItem } from "./components/KpiGrid";
import { FaUsers, FaUserCheck, FaComments, FaLightbulb, FaThumbsUp } from "react-icons/fa";
import { LayoutGrid, Users, Star, MessageCirclePlus  } from 'lucide-react';
// ---- demo data (adjust to your real series) ----
const chatsSeries = [
  { label: "W1", value: 40 },
  { label: "W2", value: 30 },
  { label: "W3", value: 20 },
  { label: "W4", value: 10 }
];

const newUsersSeries = [
  { label: "W1", value: 40 },
  { label: "W2", value: 20 },
  { label: "W3", value: 10 },
  { label: "W4", value: 40 },
];

const understoodVsMisSeries = [
  { week: "W1", understood: 60, misunderstood: 20 },
  { week: "W2", understood: 60, misunderstood: 20 },
  { week: "W3", understood: 60, misunderstood: 20 },
  { week: "W4", understood: 35, misunderstood: 45 },
];

const queries = [
  { label: "Best practices for conducting virtual interviews", value: 80 },
  { label: "Best practices for conducting face to face interviews", value: 60 },
  { label: "Tips for creating an engaging online portfolio", value: 45 },
  {
    label: "Using collaboration tools to enhance remote teamwork",
    value: 40,
  },
  { label: "Strategies for effective virtual networking", value: 30 },
  { label: "Crafting a compelling virtual brand presence", value: 20 },
];

// Use KpiGrid component from ./components/KpiGrid

export default function DashboardPage() {
  const kpiItems: KpiItem[] = [
    { title: "Total Users", value: "15K", icon: <FaUsers color="#1B8EA6" /> },
    { title: "Active Users", value: "5K", icon: <FaUserCheck color="#1B8EA6" /> },
    { title: "Chats", value: "1.1 K", icon: <FaComments color="#1B8EA6" /> },
    { title: "Understood messages", value: "80%", icon: <FaLightbulb color="#1B8EA6" /> },
    { title: "Positive Ratings", value: "2k", icon: <FaThumbsUp color="#1B8EA6" /> },
  ];
  return (
    // make full-height and scrollable so charts below are reachable on small screens
    // hide scrollbars but keep scrollability
    <div
      className="h-[calc(100vh-64px)] overflow-auto space-y-6 p-6 scrollbar-hide bg-white rounded-lg"
      style={{ scrollbarWidth: 'none' }}
    >
      {/* Header + Filters */}
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between ">
        <h2 className="text-2xl font-semibold">Dashboard</h2>

        <div className="flex flex-wrap items-center gap-4">
          <label className="flex items-center gap-2 text-sm text-gray-600">
            <span className="font-medium">Select View Option:</span>
            <select className="px-3 py-2 rounded-lg border border-gray-300 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-[#1B8EA6]">
              <option>Monthly</option>
              <option>Weekly</option>
              <option>Daily</option>
            </select>
          </label>

          <label className="flex items-center gap-2 text-sm text-gray-600">
            <span className="font-medium">Select Month:</span>
            <select className="px-3 py-2 rounded-lg border border-gray-300 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-[#1B8EA6]">
              <option>October</option>
              <option>September</option>
              <option>August</option>
            </select>
          </label>
        </div>
      </div>

      {/* KPI Cards */}
    <div>
      <KpiGrid items={kpiItems} />
    </div>

      {/* Charts */}
      <div className="grid gap-6 grid-cols-1 xl:grid-cols-2">
        {/* Chats Area Chart */}
    <div className="rounded-xl bg-white border border-gray-200 shadow-sm p-4 h-80 min-h-[220px]">
          <div className="flex items-center justify-between mb-2">
            <div className="text-base text-gray-700 font-medium">Chats</div>
            <button className="p-2 text-gray-500 hover:text-gray-700" aria-label="more">
              ⋮
            </button>
          </div>
          <div className="text-2xl font-semibold mb-2">1.1 K</div>

          <ResponsiveContainer width="100%" height="70%">
            <AreaChart data={chatsSeries} margin={{ left: 0, right: 0, top: 8, bottom: 0 }}>
              <defs>
                <linearGradient id="chatsFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#1B8EA6" stopOpacity={0.35} />
                  <stop offset="95%" stopColor="#1B8EA6" stopOpacity={0.05} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="label" tickLine={false} axisLine={false} />
              <YAxis tickLine={false} axisLine={false} />
              <Tooltip cursor={{ stroke: "#1B8EA6", strokeWidth: 1, opacity: 0.3 }} />
              <Area
                type="monotone"
                dataKey="value"
                stroke="#1B8EA6"
                strokeWidth={2}
                fill="url(#chatsFill)"
                activeDot={{ r: 4 }}
                dot={{ r: 3 }}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>

        {/* New Users Area Chart */}
  <div className="rounded-xl bg-white border border-gray-200 shadow-sm p-4 h-80 min-h-[220px]">
          <div className="flex items-center justify-between mb-2">
            <div className="text-base text-gray-700 font-medium">New Users</div>
            <button className="p-2 text-gray-500 hover:text-gray-700" aria-label="more">
              ⋮
            </button>
          </div>
          <div className="text-2xl font-semibold mb-2">400</div>

          <ResponsiveContainer width="100%" height="70%">
            <AreaChart data={newUsersSeries} margin={{ left: 0, right: 0, top: 8, bottom: 0 }}>
              <defs>
                <linearGradient id="usersFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#1B8EA6" stopOpacity={0.35} />
                  <stop offset="95%" stopColor="#1B8EA6" stopOpacity={0.05} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="label" tickLine={false} axisLine={false} />
              <YAxis tickLine={false} axisLine={false} />
              <Tooltip cursor={{ stroke: "#1B8EA6", strokeWidth: 1, opacity: 0.3 }} />
              <Area
                type="monotone"
                dataKey="value"
                stroke="#1B8EA6"
                strokeWidth={2}
                fill="url(#usersFill)"
                activeDot={{ r: 4 }}
                dot={{ r: 3 }}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Queries + Bar chart */}
      <div className="grid gap-6 grid-cols-1 xl:grid-cols-2">
        {/* Most Asked Queries */}
        <div className="rounded-xl bg-white border border-gray-200 shadow-sm p-4">
          <div className="flex items-center justify-between mb-4">
            <div className="text-lg font-semibold">Most Asked Queries</div>
            <button
              className="rounded-md border border-gray-200 px-3 py-1 text-sm text-gray-600 hover:bg-gray-50"
              aria-label="download"
            >
              ⬇️
            </button>
          </div>

          <ul className="space-y-4">
            {queries.map((q) => (
              <li key={q.label} className="space-y-1">
                <div className="text-sm text-gray-700">{q.label}</div>
                <div className="flex items-center gap-3">
                  <div className="h-2 flex-1 rounded-full bg-[#ECF8FB]">
                    <div
                      className="h-2 rounded-full bg-[#1B8EA6]"
                      style={{ width: `${q.value}%` }}
                    />
                  </div>
                  <span className="text-sm text-gray-600 w-8 text-right">{q.value}</span>
                </div>
              </li>
            ))}
          </ul>
        </div>

        {/* Understood / Misunderstood stacked bar */}
        <div className="rounded-xl bg-white border border-gray-200 shadow-sm p-4">
          <div className="text-lg font-semibold mb-1">
            Understood/Misunderstood Messages
          </div>
          <div className="text-sm text-gray-600 mb-3">
            <span className="inline-flex items-center mr-4">
              <span className="inline-block h-3 w-3 rounded-sm bg-[#0C6879] mr-2" />
              Understood Messages
            </span>
            <span className="inline-flex items-center">
              <span className="inline-block h-3 w-3 rounded-sm bg-[#9EDBE6] mr-2" />
              Misunderstood Messages
            </span>
          </div>

        <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
                <BarChart
                data={understoodVsMisSeries}
                margin={{ left: 8, right: 8, top: 8, bottom: 0 }}
                barSize={12}              // <— makes each bar slimmer
                barCategoryGap="45%"      // <— increases gap between weeks
                >
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="week" tickLine={false} axisLine={false} />
                <YAxis
                    tickLine={false}
                    axisLine={false}
                    domain={[0, 80]}        // <— match the 0–80 scale in your shot
                    ticks={[0, 20, 40, 60, 80]}
                />
                <Tooltip />
                <Bar dataKey="understood" stackId="a" fill="#0C6879" radius={[8, 8, 0, 0]} />
                <Bar dataKey="misunderstood" stackId="a" fill="#9EDBE6" radius={[8, 8, 0, 0]} />
                </BarChart>
            </ResponsiveContainer>
        </div>

        </div>
      </div>
    </div>
  );
}
