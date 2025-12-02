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
import { LayoutGrid, Users, Star, MessageCirclePlus, ChevronDown, Calendar } from 'lucide-react';
import { GoDownload } from "react-icons/go";
import { useTranslation } from "@/utils/translations";
import { getAdminEmail } from "@/utils/sessionStorage";
import { useAdminLanguage } from "../../contexts/AdminLanguageContext";

// --- API integration ---
// const API_BASE = "http://127.0.0.1:8000/insights/summary";
// --- API integration ---
// const API_BASE = "http://127.0.0.1:8000/insights/summary";
const CURRENT_YEAR = new Date().getFullYear();

// Utility function to get 7-day ranges that cover all days in a month
const getWeekRangesForMonth = (year: number, month: number) => {
  const firstDay = new Date(year, month - 1, 1);
  const lastDay = new Date(year, month, 0);
  const totalDays = lastDay.getDate();
  const ranges = [];
  
  // Create ranges ensuring each range is exactly 7 days
  // For months with 30 days: last range is 24-30
  // For months with 31 days: last range is 25-31
  const maxStartDay = totalDays === 30 ? 24 : totalDays === 31 ? 25 : totalDays - 6;
  
  for (let startDay = 1; startDay <= maxStartDay; startDay++) {
    const endDay = Math.min(startDay + 6, totalDays); // Ensure we don't exceed month end
    
    const startDate = new Date(year, month - 1, startDay);
    const endDate = new Date(year, month - 1, endDay);
    
    ranges.push({
      value: startDay,
      label: `${startDay}-${endDay}`,
      startDate: startDate,
      endDate: endDate,
      startDay: startDay,
      endDay: endDay
    });
  }
  
  return ranges;
};

// Utility function to format date for display
const formatDate = (date: Date) => {
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
};

// Utility function to calculate dynamic Y-axis domain
const calculateYAxisDomain = (data: any[], dataKey: string, padding: number = 0.1) => {
  if (!data || data.length === 0) return [0, 10];
  
  const values = data.map(item => item[dataKey] || 0).filter(val => !isNaN(val));
  if (values.length === 0) return [0, 10];
  
  const min = Math.min(...values);
  const max = Math.max(...values);
  
  // If all values are 0, return a small range
  if (max === 0) return [0, 10];
  
  // Add padding to the range
  const range = max - min;
  const paddingAmount = range * padding;
  
  const domainMin = Math.max(0, min - paddingAmount);
  const domainMax = max + paddingAmount;
  
  // Round up to nice numbers
  const niceMax = Math.ceil(domainMax / 5) * 5;
  
  return [domainMin, niceMax];
};

// Utility function to calculate Y-axis domain for stacked data
const calculateStackedYAxisDomain = (data: any[], keys: string[], padding: number = 0.1) => {
  if (!data || data.length === 0) return [0, 10];
  
  let maxTotal = 0;
  data.forEach(item => {
    const total = keys.reduce((sum, key) => sum + (item[key] || 0), 0);
    maxTotal = Math.max(maxTotal, total);
  });
  
  if (maxTotal === 0) return [0, 10];
  
  const domainMax = maxTotal * (1 + padding);
  const niceMax = Math.ceil(domainMax / 10) * 10;
  
  return [0, niceMax];
};

// Calendar component for weekly view selection
const WeekCalendar = ({ 
  year, 
  month, 
  selectedWeekRange, 
  onSelectWeekRange, 
  isOpen, 
  onClose 
}: {
  year: number;
  month: number;
  selectedWeekRange: any;
  onSelectWeekRange: (range: any) => void;
  isOpen: boolean;
  onClose: () => void;
}) => {
  if (!isOpen) return null;

  const firstDay = new Date(year, month - 1, 1);
  const lastDay = new Date(year, month, 0);
  const totalDays = lastDay.getDate();
  const firstDayOfWeek = firstDay.getDay(); // 0 = Sunday, 1 = Monday, etc.

  // Generate calendar days
  const calendarDays = [];
  
  // Add empty cells for days before the first day of the month
  for (let i = 0; i < firstDayOfWeek; i++) {
    calendarDays.push({ day: null, isCurrentMonth: false });
  }
  
  // Add days of the month
  for (let day = 1; day <= totalDays; day++) {
    calendarDays.push({ day, isCurrentMonth: true });
  }

  // Helper function to check if a day is in the selected range
  const isDayInSelectedRange = (day: number) => {
    if (!selectedWeekRange) return false;
    return day >= selectedWeekRange.startDay && day <= selectedWeekRange.endDay;
  };

  // Helper function to create a week range from a start day
  const createWeekRangeFromStartDay = (startDay: number) => {
    const endDay = Math.min(startDay + 6, totalDays); // Always 7 days, but don't exceed month end
    const startDate = new Date(year, month - 1, startDay);
    const endDate = new Date(year, month - 1, endDay);
    
    return {
      value: startDay,
      label: `${startDay}-${endDay}`,
      startDate: startDate,
      endDate: endDate,
      startDay: startDay,
      endDay: endDay
    };
  };

  return (
    <div className="absolute top-full left-0 mt-1 bg-white border border-gray-300 rounded-lg shadow-lg z-50 p-4 min-w-[280px] week-calendar-content">
      <div className="text-center mb-3 font-medium text-gray-700">
        {new Date(year, month - 1).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })}
      </div>
      
      {/* Calendar header */}
      <div className="grid grid-cols-7 gap-1 mb-2">
        {['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map(day => (
          <div key={day} className="text-xs text-gray-500 text-center py-1 font-medium">
            {day}
          </div>
        ))}
      </div>
      
      {/* Calendar grid */}
      <div className="grid grid-cols-7 gap-1">
        {calendarDays.map((calendarDay, index) => {
          if (!calendarDay.isCurrentMonth) {
            return <div key={`empty-${index}`} className="h-8"></div>;
          }

          const day = calendarDay.day!;
          const isInSelectedRange = isDayInSelectedRange(day);
          const isStartDay = selectedWeekRange && day === selectedWeekRange.startDay;
          const isEndDay = selectedWeekRange && day === selectedWeekRange.endDay;
          
          // Check if this day can be a valid start day for a 7-day range
          const canBeStartDay = day <= (totalDays === 30 ? 24 : totalDays === 31 ? 25 : totalDays - 6);
          const isValidDay = canBeStartDay;

          return (
            <button
              key={`day-${day}-${month}-${year}`}
              className={`
                h-8 text-sm rounded-md transition-colors relative
                ${isInSelectedRange 
                  ? 'bg-[#0A5A5F] text-white font-semibold' 
                  : isValidDay 
                    ? 'hover:bg-gray-100 text-gray-700 cursor-pointer'
                    : 'text-gray-400 cursor-not-allowed opacity-50'
                }
                ${isStartDay ? 'rounded-l-md' : ''}
                ${isEndDay ? 'rounded-r-md' : ''}
              `}
              onClick={(e) => {
                e.stopPropagation(); // Prevent event bubbling
                if (isValidDay) {
                  const weekRange = createWeekRangeFromStartDay(day);
                  onSelectWeekRange(weekRange);
                  // Don't close immediately - let user see the selection
                }
              }}
              title={isValidDay ? `Click to select ${day}-${Math.min(day + 6, totalDays)}` : 'Cannot start a 7-day range from this date'}
              disabled={!isValidDay}
            >
              {day}
            </button>
          );
        })}
      </div>
      
      {/* Week range info */}
      <div className="mt-3 pt-3 border-t border-gray-200 text-center">
        {selectedWeekRange ? (
          <>
            <div className="text-sm text-gray-600">
              Selected: <span className="font-medium text-[#0A5A5F]">
                {selectedWeekRange.startDay}-{selectedWeekRange.endDay}
              </span>
            </div>
            <button
              onClick={(e) => {
                e.stopPropagation();
                onClose();
              }}
              className="mt-2 px-4 py-1 bg-[#0A5A5F] text-white text-sm rounded-md hover:bg-[#083F4B]"
            >
              Done
            </button>
          </>
        ) : (
          <div className="text-xs text-gray-500">
            Click any highlighted date to select 7 days from that date
          </div>
        )}
      </div>
    </div>
  );
};

// Use KpiGrid component from ./components/KpiGrid

export default function DashboardPage() {
  const { selectedLanguage } = useAdminLanguage();
  const { t } = useTranslation(selectedLanguage);
  
  // Get admin email from sessionStorage
  const adminEmail = getAdminEmail();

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
  const [filterWeekRange, setFilterWeekRange] = useState<any>(undefined);


  // Dropdown open states
  const [viewDropdownOpen, setViewDropdownOpen] = useState(false);
  const [yearDropdownOpen, setYearDropdownOpen] = useState(false);
  const [monthDropdownOpen, setMonthDropdownOpen] = useState(false);
  const [langDropdownOpen, setLangDropdownOpen] = useState(false);
  const [weekDropdownOpen, setWeekDropdownOpen] = useState(false);
  const [weekCalendarOpen, setWeekCalendarOpen] = useState(false);


  // Update KPI titles when language changes (without API call)
  React.useEffect(() => {
    if (kpiItems.length > 0) {
      setKpiItems(prevItems => [
        { ...prevItems[0], title: t("totalUsers") },
        { ...prevItems[1], title: t("activeUsers") },
        { ...prevItems[2], title: t("chats") },
        { ...prevItems[3], title: t("understoodMessage") },
        { ...prevItems[4], title: t("possitiveRating") },
      ]);
    }
  }, [selectedLanguage]); // Removed 't' from dependencies to prevent infinite loop

  // Close dropdowns on outside click
  React.useEffect(() => {
    function handleClick(e: MouseEvent) {
      const dropdowns = document.querySelectorAll('.dashboard-dropdown-trigger');
      const calendarTrigger = document.querySelector('.week-calendar-trigger');
      const calendarContent = document.querySelector('.week-calendar-content');
      let clickedDropdown = false;
      let clickedCalendar = false;
      
      dropdowns.forEach(el => {
        if (el.contains(e.target as Node)) clickedDropdown = true;
      });
      
      if (calendarTrigger && calendarTrigger.contains(e.target as Node)) {
        clickedCalendar = true;
      }
      
      // Also check if click is inside the calendar content
      if (calendarContent && calendarContent.contains(e.target as Node)) {
        clickedCalendar = true;
      }
      
      if (!clickedDropdown && !clickedCalendar) {
        setViewDropdownOpen(false);
        setYearDropdownOpen(false);
        setMonthDropdownOpen(false);
        setLangDropdownOpen(false);
        setWeekDropdownOpen(false);
        setWeekCalendarOpen(false);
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
      active_window_seconds: 120,
      adminEmail: adminEmail,
    })
      .then((data) => {
        setKpiItems([
          { title: t("totalUsers"), value: String(data.tiles?.total_users ?? "-"), icon: <FaUsers color="#1B8EA6" /> },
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
      week: filterView === 'weekly' ? filterWeekRange?.value : undefined,
      lang: filterLang,
      active_window_seconds: 120,
      adminEmail: adminEmail,
    })
      .then((data) => {
        setKpiItems([
          { title: t("totalUsers"), value: String(data.tiles?.total_users ?? "-"), icon: <FaUsers color="#1B8EA6" /> },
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
  };

  // Reset filter
  const handleReset = () => {
    const defaultMonth = new Date().getMonth() + 1;
    setFilterView("monthly");
    setFilterMonth(defaultMonth);
    setFilterYear(CURRENT_YEAR);
    setFilterLang("en");
    setFilterWeekRange(undefined);
    setWeekCalendarOpen(false);

    // Reset the main state and reload data
    setView("monthly");
    setMonth(defaultMonth);
    setYear(CURRENT_YEAR);
    setLang("en");
    setLoading(true);
    setError("");

    getDashboardSummary({
      view: "monthly",
      year: CURRENT_YEAR,
      month: defaultMonth,
      lang: "en",
      active_window_seconds: 120,
      adminEmail: adminEmail,
    })
      .then((data) => {
        setKpiItems([
          { title: t("totalUsers"), value: String(data.tiles?.total_users ?? "-"), icon: <FaUsers color="#1B8EA6" /> },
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

  <div className="w-full rounded-lg border bg-white p-4 flex flex-col md:flex-row md:flex-wrap xl:flex-nowrap md:items-end md:gap-4 gap-6">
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

          {/* Week Calendar (only for weekly) */}
          {filterView === 'weekly' && (
            <div className="flex flex-col gap-1 w-full min-w-[140px] flex-1 max-w-xs relative">
              <span className="font-medium text-sm text-gray-700 mb-1">{t("selectWeek")}</span>
              <button
                type="button"
                className="px-3 py-2 rounded-lg border border-gray-300 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-[#0A5A5F] text-left w-full flex items-center justify-between week-calendar-trigger"
                onClick={() => {
                  setWeekCalendarOpen((open) => !open);
                  setMonthDropdownOpen(false);
                  setViewDropdownOpen(false);
                  setYearDropdownOpen(false);
                  setLangDropdownOpen(false);
                }}
              >
                <span>{filterWeekRange?.label ?? t('selectWeek')}</span>
                <Calendar className="w-4 h-4 ml-2 text-gray-500" />
              </button>
              <WeekCalendar
                year={filterYear}
                month={filterMonth}
                selectedWeekRange={filterWeekRange}
                onSelectWeekRange={setFilterWeekRange}
                isOpen={weekCalendarOpen}
                onClose={() => setWeekCalendarOpen(false)}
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
            <div className="text-base text-gray-700 font-medium">{t("totalMessages")}</div>
            {/* <button className="p-2 text-gray-500 hover:text-gray-700" aria-label="more">⋮</button> */}
          </div>
          {/* <div className="text-4xl font-semibold mb-2 text-[#014554]">{kpiItems[2]?.value ?? "-"}</div> */}
          <ResponsiveContainer width="100%" height="70%">
            <AreaChart data={chatsSeries} margin={{ left: 0, right: 20, top: 8, bottom: 0 }}>
              <defs>
                <linearGradient id="chatsFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#1B8EA6" stopOpacity={0.35} />
                  <stop offset="95%" stopColor="#1B8EA6" stopOpacity={0.05} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="label" tickLine={false} axisLine={false} />
              <YAxis tickLine={false} axisLine={false} domain={calculateYAxisDomain(chatsSeries, 'value')} />
              <Tooltip
                cursor={{ stroke: "#1B8EA6", strokeWidth: 1, opacity: 0.3 }}
                formatter={(value: any, name: string) => [value, name === 'value' ? t('value') : name]}
              />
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
            <div className="text-base text-gray-700 font-medium">{t("userEngagement")}</div>
            {/* <button className="p-2 text-gray-500 hover:text-gray-700" aria-label="more">⋮</button> */}
          </div>
          {/* <div className="text-4xl font-semibold mb-2 text-[#014554]">{kpiItems[0]?.value ?? "-"}</div> */}
          <ResponsiveContainer width="100%" height="70%">
            <AreaChart data={newUsersSeries} margin={{ left: 0, right: 20, top: 8, bottom: 0 }}>
              <defs>
                <linearGradient id="usersFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#1B8EA6" stopOpacity={0.35} />
                  <stop offset="95%" stopColor="#1B8EA6" stopOpacity={0.05} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="label" tickLine={false} axisLine={false} />
              <YAxis tickLine={false} axisLine={false} domain={calculateYAxisDomain(newUsersSeries, 'value')} />
              <Tooltip
                cursor={{ stroke: "#1B8EA6", strokeWidth: 1, opacity: 0.3 }}
                formatter={(value: any, name: string) => [value, name === 'value' ? t('value') : name]}
              />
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
            <div className="text-lg font-semibold">{t("mostAskedQueries")}</div>
            <button className="rounded-md border border-gray-200 px-3 py-1 text-sm text-gray-600 hover:bg-gray-50 disabled:opacity-60 disabled:cursor-not-allowed" aria-label="download" disabled={loading} onClick={async () => {
              try {
                setLoading(true);
                const countHeader = filterLang === "ja" ? "カウント" : "Count";
                const nameParts = [
                  "top_queries",
                  filterYear,
                  filterView,
                  filterView !== "yearly" ? `m${filterMonth}` : undefined,
                  filterView === "weekly" && filterWeekRange?.label ? `w${filterWeekRange.label}` : undefined,
                  filterLang,
                ].filter(Boolean);
                const downloadName = `${nameParts.join("_")}.csv`;
                const params = {
                  view: filterView,
                  year: filterYear,
                  month: filterView !== 'yearly' ? filterMonth : (undefined as any),
                  week: filterView === 'weekly' ? filterWeekRange?.value : undefined,
                  lang: filterLang,
                  active_window_seconds: 120,
                  adminEmail: adminEmail,
                  fileName: downloadName,
                  countHeader,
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
                <li className="text-gray-400 text-sm">{t("noQueryFound")}</li>
              ) : (
                queries.map((q: any) => {
                  // Calculate the maximum value for percentage calculation
                  const maxValue = Math.max(...queries.map((query: any) => query.value));
                  const percentage = maxValue > 0 ? (q.value / maxValue) * 100 : 0;
                  
                  return (
                    <li key={q.label} className="space-y-1">
                      <div className="text-sm text-gray-700 truncate pr-2">{q.label}</div>
                      <div className="flex items-center gap-3">
                        <div className="h-2 flex-1 rounded-full bg-[#ECF8FB] min-w-0">
                          <div 
                            className="h-2 rounded-full bg-[#1B8EA6] transition-all duration-300" 
                            style={{ width: `${Math.min(percentage, 100)}%` }} 
                          />
                        </div>
                        <span className="text-sm text-gray-600 w-12 text-right flex-shrink-0">{q.value}</span>
                      </div>
                    </li>
                  );
                })
              )}
            </ul>
          </div>
        </div>
        {/* Understood / Misunderstood stacked bar */}
        <div className="rounded-xl bg-white border border-gray-200 shadow-sm p-4">
          <div className="text-lg font-semibold mb-1">{t("understoodMisunderstoodMessages")}</div>
          <div className="text-sm text-gray-600 mb-3">
            <span className="inline-flex items-center mr-4">
              <span className="inline-block h-3 w-3 rounded-sm bg-[#0C6879] mr-2" />
              {t("understoodMessages")}
            </span>
            <span className="inline-flex items-center">
              <span className="inline-block h-3 w-3 rounded-sm bg-[#9EDBE6] mr-2" />
              {t("misunderstoodMessages")}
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
                <YAxis tickLine={false} axisLine={false} domain={calculateStackedYAxisDomain(understoodVsMisSeries, ['understood', 'misunderstood'])} />
                <Tooltip
                  formatter={(value: any, name: string) => {
                    const translatedName = name === 'understood' ? t('understood') : name === 'misunderstood' ? t('misunderstood') : name;
                    return [value, translatedName];
                  }}
                />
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
