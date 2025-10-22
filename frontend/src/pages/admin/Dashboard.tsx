import React, { useEffect, useState } from "react";
import { getDashboardSummary, exportTopQueries8010, getDashboardSummary8010 } from "../../services/adminDashboardService";
import Loader from "./components/Loader";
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
import CustomDropdown from "./components/CustomDropdown";
import { FaUsers, FaUserCheck, FaComments, FaLightbulb, FaThumbsUp } from "react-icons/fa";
import { FiFilter } from "react-icons/fi";
import { LayoutGrid, Users, Star, MessageCirclePlus, ChevronDown } from 'lucide-react';
import { GoDownload } from "react-icons/go";
import { useTranslation } from "@/utils/translations";
import { useAdminLanguage } from "../../contexts/AdminLanguageContext";

// --- API integration ---
// const API_BASE = "http://127.0.0.1:8000/insights/summary";
// --- API integration ---
// const API_BASE = "http://127.0.0.1:8000/insights/summary";
const CURRENT_YEAR = new Date().getFullYear();

// Use KpiGrid component from ./components/KpiGrid

export default function DashboardPage() {
  const { selectedLanguage } = useAdminLanguage();
  const { t } = useTranslation(selectedLanguage);

  // Define arrays inside component to use translations
  const MONTHS = [
    { value: 1, label: t("january") },
    { value: 2, label: t("february") },
    { value: 3, label: t("march") },
    { value: 4, label: t("april") },
    { value: 5, label: t("may") },
    { value: 6, label: t("june") },
    { value: 7, label: t("july") },
    { value: 8, label: t("august") },
    { value: 9, label: t("september") },
    { value: 10, label: t("october") },
    { value: 11, label: t("november") },
    { value: 12, label: t("december") },
  ];
  const VIEWS = [
    { value: "monthly", label: t("monthly") },
    { value: "weekly", label: t("weekly") },
    { value: "yearly", label: t("yearly") },
  ];
  const WEEKS = [
    { value: 1, label: t("firstWeek") },
    { value: 2, label: t("secondWeek") },
    { value: 3, label: t("thirdWeek") },
    { value: 4, label: t("fourthWeek") },
  ];
  const LANGUAGES = [
    { value: "en", label: t("english") },
    { value: "ja", label: t("japanese") },
  ];

  // State for filters
  const [view, setView] = useState("monthly");
  const [month, setMonth] = useState(new Date().getMonth() + 1); // current month (1-based)
  const [year, setYear] = useState(CURRENT_YEAR);
  const [lang, setLang] = useState("en");
  // State for API data
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [kpiItems, setKpiItems] = useState<KpiItem[]>([]);
  const [chatsSeries, setChatsSeries] = useState<any[]>([]);
  const [newUsersSeries, setNewUsersSeries] = useState<any[]>([]);
  const [understoodVsMisSeries, setUnderstoodVsMisSeries] = useState<any[]>([]);
  const [queries, setQueries] = useState<any[]>([]);

  // Controlled filter state for UI
  const [filterView, setFilterView] = useState("monthly");
  const [filterMonth, setFilterMonth] = useState(new Date().getMonth() + 1);
  const [filterYear, setFilterYear] = useState(CURRENT_YEAR);
  const [filterLang, setFilterLang] = useState("en");
  const [filterWeek, setFilterWeek] = useState<number | undefined>(undefined);

  // Dropdown open states
  const [viewDropdownOpen, setViewDropdownOpen] = useState(false);
  const [yearDropdownOpen, setYearDropdownOpen] = useState(false);
  const [monthDropdownOpen, setMonthDropdownOpen] = useState(false);
  const [langDropdownOpen, setLangDropdownOpen] = useState(false);
  const [weekDropdownOpen, setWeekDropdownOpen] = useState(false);

  // Close dropdowns on outside click
  React.useEffect(() => {
    function handleClick(e: MouseEvent) {
      const dropdowns = document.querySelectorAll('.dashboard-dropdown-trigger');
      let clickedDropdown = false;
      dropdowns.forEach(el => {
        if (el.contains(e.target as Node)) clickedDropdown = true;
      });
      if (!clickedDropdown) {
        setViewDropdownOpen(false);
        setYearDropdownOpen(false);
        setMonthDropdownOpen(false);
        setLangDropdownOpen(false);
      }
    }
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, []);
  // Initial API call on mount
  useEffect(() => {
    setLoading(true);
    setError("");
    getDashboardSummary({
      view: "monthly",
      year: CURRENT_YEAR,
      month: new Date().getMonth() + 1,
      lang: "en",
      active_window_seconds: 15,
    })
      .then((data) => {
        setKpiItems([
          { title:  t("totalUsers"), value: String(data.tiles?.total_users ?? "-"), icon: <FaUsers color="#1B8EA6" /> },
          { title: t("activeUsers"), value: String(data.tiles?.active_users ?? "-"), icon: <FaUserCheck color="#1B8EA6" /> },
          { title: t("chats"), value: String(data.tiles?.chats ?? "-"), icon: <FaComments color="#1B8EA6" /> },
          { title: t("understoodMessage"), value: `${data.tiles?.understood_pct ?? 0}%`, icon: <FaLightbulb color="#1B8EA6" /> },
          { title: t("possitiveRating"), value: String(data.tiles?.positive_ratings ?? "-"), icon: <FaThumbsUp color="#1B8EA6" /> },
        ]);
        setChatsSeries(data.series?.chats ?? []);
        setNewUsersSeries(data.series?.new_users ?? []);
        setUnderstoodVsMisSeries(
          (data.series?.understood_vs_mis ?? []).map((d: any) => ({
            week: d.label,
            understood: d.understood,
            misunderstood: d.misunderstood,
          }))
        );
        setQueries(data.series?.top_queries ?? []);
      })
      .catch(() => {
        setError("Failed to load dashboard data");
      })
      .finally(() => setLoading(false));
  }, []);

  // Years dropdown: last 5 years
  const years = Array.from({ length: 50 }, (_, i) => CURRENT_YEAR - i);

  // API call only on Filter button click
  const handleFilter = () => {
    setView(filterView);
    setMonth(filterMonth);
    setYear(filterYear);
    setLang(filterLang);
    setLoading(true);
    setError("");
    getDashboardSummary({
      view: filterView,
      year: filterYear,
      month: filterView !== 'yearly' ? filterMonth : (undefined as any),
      week: filterView === 'weekly' ? filterWeek : undefined,
      lang: filterLang,
      active_window_seconds: 15,
    })
      .then((data) => {
        setKpiItems([
          { title: "Total Users", value: String(data.tiles?.total_users ?? "-"), icon: <FaUsers color="#1B8EA6" /> },
          { title: "Active Users", value: String(data.tiles?.active_users ?? "-"), icon: <FaUserCheck color="#1B8EA6" /> },
          { title: "Chats", value: String(data.tiles?.chats ?? "-"), icon: <FaComments color="#1B8EA6" /> },
          { title: "Understood messages", value: `${data.tiles?.understood_pct ?? 0}%`, icon: <FaLightbulb color="#1B8EA6" /> },
          { title: "Positive Ratings", value: String(data.tiles?.positive_ratings ?? "-"), icon: <FaThumbsUp color="#1B8EA6" /> },
        ]);
        setChatsSeries(data.series?.chats ?? []);
        setNewUsersSeries(data.series?.new_users ?? []);
        setUnderstoodVsMisSeries(
          (data.series?.understood_vs_mis ?? []).map((d: any) => ({
            week: d.label,
            understood: d.understood,
            misunderstood: d.misunderstood,
          }))
        );
        setQueries(data.series?.top_queries ?? []);
      })
      .catch(() => {
        setError("Failed to load dashboard data");
      })
      .finally(() => setLoading(false));
  };

  // Reset filter
  const handleReset = () => {
    setFilterView("monthly");
    setFilterMonth(10);
    setFilterYear(CURRENT_YEAR);
    setFilterLang("ja");
    setFilterWeek(undefined);
  };

  return (
    // make full-height and scrollable so charts below are reachable on small screens
    // hide scrollbars but keep scrollability
    <div
      className="h-[calc(100vh-64px)] overflow-auto space-y-6 p-6 scrollbar-hide bg-white rounded-lg"
      style={{ scrollbarWidth: 'none' }}
    >
      {/* Header + Filters */}
      <div className="flex flex-col gap-4 md:items-center md:justify-between ">
        <div className="text-2xl font-semibold text-left w-full">{t("dashboard")} </div>

  <div className="w-full rounded-lg border bg-white p-4 flex flex-col md:flex-row md:flex-wrap lg:flex-nowrap md:items-end md:gap-4 gap-6">
          {/* View Option Dropdown */}
          <div className="flex flex-col gap-1 w-full min-w-[140px] flex-1 max-w-xs relative">
            <span className="font-medium text-sm text-gray-700 mb-1">{t("selectViewOption")}</span>
            <button
              type="button"
              className="px-3 py-2 rounded-lg border border-gray-300 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-[#0A5A5F] text-left w-full flex items-center justify-between dashboard-dropdown-trigger"
              onClick={() => {
                setViewDropdownOpen((open) => !open);
                setYearDropdownOpen(false);
                setMonthDropdownOpen(false);
                setLangDropdownOpen(false);
              }}
            >
              <span>{VIEWS.find(v => v.value === filterView)?.label}</span>
              <ChevronDown className="w-4 h-4 ml-2 text-gray-500" />
            </button>
            <CustomDropdown
              open={viewDropdownOpen}
              options={VIEWS}
              onSelect={val => setFilterView(val)}
              onClose={() => setViewDropdownOpen(false)}
            />
          </div>
          {/* Year Dropdown */}
          <div className="flex flex-col gap-1 w-full min-w-[100px] flex-1 max-w-xs relative">
            <span className="font-medium text-sm text-gray-700 mb-1">{t("selectYear")}</span>
            <button
              type="button"
              className="px-3 py-2 rounded-lg border border-gray-300 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-[#0A5A5F] text-left w-full flex items-center justify-between dashboard-dropdown-trigger"
              onClick={() => {
                setYearDropdownOpen((open) => !open);
                setViewDropdownOpen(false);
                setMonthDropdownOpen(false);
                setLangDropdownOpen(false);
              }}
            >
              <span>{filterYear}</span>
              <ChevronDown className="w-4 h-4 ml-2 text-gray-500" />
            </button>
            <CustomDropdown
              open={yearDropdownOpen}
              options={years.map(y => ({ value: String(y), label: String(y) }))}
              onSelect={val => setFilterYear(Number(val))}
              onClose={() => setYearDropdownOpen(false)}
            />
          </div>
          {/* Month Dropdown (only for monthly/weekly) */}
          {(filterView === 'monthly' || filterView === 'weekly') && (
            <div className="flex flex-col gap-1 w-full min-w-[120px] flex-1 max-w-xs relative">
              <span className="font-medium text-sm text-gray-700 mb-1">{t("selectMonth")}</span>
              <button
                type="button"
                className="px-3 py-2 rounded-lg border border-gray-300 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-[#0A5A5F] text-left w-full flex items-center justify-between dashboard-dropdown-trigger"
                onClick={() => {
                  setMonthDropdownOpen((open) => !open);
                  setViewDropdownOpen(false);
                  setYearDropdownOpen(false);
                  setLangDropdownOpen(false);
                }}
              >
                <span>{MONTHS.find(m => m.value === filterMonth)?.label}</span>
                <ChevronDown className="w-4 h-4 ml-2 text-gray-500" />
              </button>
              <CustomDropdown
                open={monthDropdownOpen}
                options={MONTHS.map(m => ({ value: String(m.value), label: m.label }))}
                onSelect={val => setFilterMonth(Number(val))}
                onClose={() => setMonthDropdownOpen(false)}
              />
            </div>
          )}

          {/* Week Dropdown (only for weekly) */}
          {filterView === 'weekly' && (
            <div className="flex flex-col gap-1 w-full min-w-[120px] flex-1 max-w-xs relative">
              <span className="font-medium text-sm text-gray-700 mb-1">Select Week</span>
              <button
                type="button"
                className="px-3 py-2 rounded-lg border border-gray-300 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-[#0A5A5F] text-left w-full flex items-center justify-between dashboard-dropdown-trigger"
                onClick={() => {
                  setWeekDropdownOpen((open) => !open);
                  setMonthDropdownOpen(false);
                  setViewDropdownOpen(false);
                  setYearDropdownOpen(false);
                  setLangDropdownOpen(false);
                }}
              >
                <span>{WEEKS.find(w => w.value === (filterWeek ?? 1))?.label ?? 'First week'}</span>
                <ChevronDown className="w-4 h-4 ml-2 text-gray-500" />
              </button>
              <CustomDropdown
                open={weekDropdownOpen}
                options={WEEKS.map(w => ({ value: String(w.value), label: w.label }))}
                onSelect={val => { setFilterWeek(Number(val)); setWeekDropdownOpen(false); }}
                onClose={() => setWeekDropdownOpen(false)}
              />
            </div>
          )}
          {/* Language Dropdown */}
          <div className="flex flex-col gap-1 w-full min-w-[120px] flex-1 max-w-xs relative">
            <span className="font-medium text-sm text-gray-700 mb-1">{t("selectLanguage")}</span>
            <button
              type="button"
              className="px-3 py-2 rounded-lg border border-gray-300 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-[#0A5A5F] text-left w-full flex items-center justify-between dashboard-dropdown-trigger"
              onClick={() => {
                setLangDropdownOpen((open) => !open);
                setViewDropdownOpen(false);
                setYearDropdownOpen(false);
                setMonthDropdownOpen(false);
              }}
            >
              <span>{LANGUAGES.find(l => l.value === filterLang)?.label}</span>
              <ChevronDown className="w-4 h-4 ml-2 text-gray-500" />
            </button>
            <CustomDropdown
              open={langDropdownOpen}
              options={LANGUAGES.map(l => ({ value: l.value, label: l.label }))}
              onSelect={val => setFilterLang(val)}
              onClose={() => setLangDropdownOpen(false)}
            />
          </div>
          <div className="flex gap-2 md:mt-0 mt-6 md:ml-4 flex-shrink-0">
            <button
              className="px-5 py-2 rounded-full bg-[#0A5A5F] text-white text-sm font-semibold flex items-center gap-2 hover:bg-[#083F4B]"
              onClick={handleFilter}
            >
              <FiFilter className="text-base" /> {t("filter")}
            </button>
            <button
              className="px-5 py-2 rounded-full border border-[#0A5A5F] text-[#0A5A5F] text-sm font-semibold flex items-center gap-2 hover:bg-gray-100"
              onClick={handleReset}
            >
              <span className="text-base">&#8635;</span> {t("reset")}
            </button>
          </div>
        </div>
      </div>

      {/* KPI Cards */}
      <div>
        {error && (
          <div className="text-center py-8 text-red-500">{error}</div>
        )}
        <KpiGrid items={kpiItems} />
      </div>

      {/* Loader overlay (does not remove any code, just overlays) */}
      {loading && (
        <div className="absolute inset-0 flex items-center justify-center bg-white bg-opacity-60 z-50">
          <Loader />
        </div>
      )}

      {/* Charts */}
      <div className="grid gap-6 grid-cols-1 xl:grid-cols-2">
        {/* Chats Area Chart */}
        <div className="rounded-xl bg-white border border-gray-200 shadow-sm p-4 h-80 min-h-[240px]">
          <div className="flex items-center justify-between mb-2">
            <div className="text-base text-gray-700 font-medium">Chats</div>
            <button className="p-2 text-gray-500 hover:text-gray-700" aria-label="more">⋮</button>
          </div>
          <div className="text-4xl font-semibold mb-2 text-[#014554]">{kpiItems[2]?.value ?? "-"}</div>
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
        <div className="rounded-xl bg-white border border-gray-200 shadow-sm p-4 h-80 min-h-[240px]">
          <div className="flex items-center justify-between mb-2">
            <div className="text-base text-gray-700 font-medium">New Users</div>
            <button className="p-2 text-gray-500 hover:text-gray-700" aria-label="more">⋮</button>
          </div>
          <div className="text-4xl font-semibold mb-2 text-[#014554]">{kpiItems[0]?.value ?? "-"}</div>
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
            <button className="rounded-md border border-gray-200 px-3 py-1 text-sm text-gray-600 hover:bg-gray-50 disabled:opacity-60 disabled:cursor-not-allowed" aria-label="download" disabled={loading} onClick={async () => {
              try {
                setLoading(true);
                const params = {
                  view: filterView,
                  year: filterYear,
                  month: filterView !== 'yearly' ? filterMonth : (undefined as any),
                  week: filterView === 'weekly' ? filterWeek : undefined,
                  lang: filterLang,
                  active_window_seconds: 120,
                  adminEmail: 'user10@example.com',
                } as any;
                // Optional non-download hit (mirror first curl)
                await getDashboardSummary8010(params);
                // Trigger download for top queries (mirror second curl)
                await exportTopQueries8010(params);
              } catch (e) {
                console.error('Export failed', e);
              } finally {
                setLoading(false);
              }
            }}>
              <GoDownload className="text-base" aria-hidden="true" />
            </button>
          </div>
          <div className="max-h-[300px] overflow-y-auto scrollbar-hide" style={{ scrollbarWidth: 'none' }}>
            <ul className="space-y-4">
              {queries.length === 0 ? (
                <li className="text-gray-400 text-sm">No queries found.</li>
              ) : (
                queries.map((q: any) => (
                  <li key={q.label} className="space-y-1">
                    <div className="text-sm text-gray-700">{q.label}</div>
                    <div className="flex items-center gap-3">
                      <div className="h-2 flex-1 rounded-full bg-[#ECF8FB]">
                        <div className="h-2 rounded-full bg-[#1B8EA6]" style={{ width: `${q.value}%` }} />
                      </div>
                      <span className="text-sm text-gray-600 w-8 text-right">{q.value}</span>
                    </div>
                  </li>
                ))
              )}
            </ul>
          </div>
        </div>
        {/* Understood / Misunderstood stacked bar */}
        <div className="rounded-xl bg-white border border-gray-200 shadow-sm p-4">
          <div className="text-lg font-semibold mb-1">Understood/Misunderstood Messages</div>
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
                barSize={12}
                barCategoryGap="45%"
              >
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="week" tickLine={false} axisLine={false} />
                <YAxis tickLine={false} axisLine={false} domain={[0, 80]} ticks={[0, 100, 200, 300, 400]} />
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
