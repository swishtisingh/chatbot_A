import React, { useEffect, useState } from "react";
import { FaUsers, FaUserCheck, FaUserTimes, FaUserPlus } from "react-icons/fa";
import { GoDownload } from "react-icons/go";
import { FiSearch } from "react-icons/fi";
import KpiGrid, { KpiItem } from "./components/KpiGrid";
import CustomDropdown from "./components/CustomDropdown";
import DataTable from "./components/DataTable";
import Loader from "./components/Loader";
import { getUsers, GetUsersResponse, UserApi } from "../../services/adminDashboardService";
import { useTranslation } from "@/utils/translations";
import { getAdminEmail } from "@/utils/sessionStorage";
import { useAdminLanguage } from "../../contexts/AdminLanguageContext";

// small shared badge (kept here per your ask)
function StatusBadge({ isActive, t }) {
  const statusText = isActive ? t("active") : t("inactive");
  const bgColor = isActive ? "bg-emerald-50" : "bg-red-50";
  const textColor = isActive ? "text-emerald-700" : "text-red-700";
  const ringColor = isActive ? "ring-emerald-200" : "ring-red-200";
  const dotColor = isActive ? "bg-emerald-500" : "bg-red-500";
  return (
    <span className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm ring-1 ${bgColor} ${textColor} ${ringColor}`}>
      <span className={`h-2 w-2 rounded-full ${dotColor}`} />
      {statusText}
    </span>
  );
}

// dynamic columns for the table (kept here)

// icons for KPI cards (kept here)
const ICONS = {
  users: <FaUsers className="text-[#1B8EA6]" />,
  active: <FaUserCheck className="text-[#1B8EA6]" />,
  inactive: <FaUserTimes className="text-[#1B8EA6]" />,
  new: <FaUserPlus className="text-[#1B8EA6]" />,
};

  function Users() {
    const { selectedLanguage } = useAdminLanguage();
    const { t } = useTranslation(selectedLanguage);
    const langCode = selectedLanguage === "Japanese" ? "ja" : "en";
    const [users, setUsers] = useState<UserApi[]>([]);
    const [totalCount, setTotalCount] = useState(0);
    const [loading, setLoading] = useState(false);
    const [page, setPage] = useState(1);
    const pageSize = 20;
    const [status, setStatus] = useState<'all' | 'active' | 'inactive'>('all');
    const [statusDropdownOpen, setStatusDropdownOpen] = useState(false);
    const [searchQuery, setSearchQuery] = useState("");
    // KPIs
    const [kpis, setKpis] = useState<KpiItem[]>([]);

    // Get admin email from sessionStorage
    const adminEmail = getAdminEmail();

    // Define columns inside component to use translations
    const usersColumns = [
      {
        key: "name",
        header: t("profile"),
        width: "min-w-[240px]",
        render: (row) => (
          <div className="flex items-center gap-3">
            {/* <img src={row.avatar} alt={row.name} className="h-9 w-9 rounded-full object-cover" /> */}
            <span className="text-[15px] font-medium text-gray-900">{row.name}</span>
          </div>
        ),
        sortValue: (row) => row.name.toLowerCase(),
      },
      {
        key: "id",
        header: t("userId"),
        width: "min-w-[140px]",
        render: (row) => <span className="font-medium text-gray-600">{row.email}</span>,
        sortValue: (row) => row.email,
      },
      {
        key: "conversations",
        header: t("conversations"),
        width: "min-w-[140px]",
        render: (row) => <span className="text-gray-600 font-medium">{row.conversations}</span>,
        sortValue: (row) => row.conversations,
        align: "text-left",
      },
      {
        key: "status",
        header: t("status"),
        width: "min-w-[140px]",
        render: (row) => <StatusBadge isActive={row.is_active === 1} t={t} />,
        sortValue: (row) => row.status,
      },
    ];
  
    useEffect(() => {
      let ignore = false;
      async function fetchUsers() {
        setLoading(true);
        try {
          const res = await getUsers({
            status,
            sort: 'name_asc',
            limit: pageSize,
            offset: (page - 1) * pageSize,
            adminEmail: adminEmail,
            q: searchQuery.trim() || undefined,
            lang: langCode,
          });
          if (ignore) return;
          setUsers(res.items);
          setTotalCount(res.total_count);
          // KPIs: total users, active users, inactive users, new users (dummy for now)
          setKpis([
            { title: t("totalUsers"), value: String(res.total_count), icon: <FaUsers color="#1B8EA6" /> },
            { title: t("platformActiveUsers"), value: String(res.total_active_count), icon: <FaUserCheck color="#1B8EA6" /> },
            { title: t("inactiveUsers"), value: String(res.total_inActive_count), icon: <FaUserTimes color="#1B8EA6" /> },
            // { title: "New Users", value: "-", icon: <FaUserPlus color="#1B8EA6" /> },
          ]);
        } catch (e) {
          setUsers([]);
          setTotalCount(0);
        } finally {
          setLoading(false);
        }
      }
      fetchUsers();
      return () => { ignore = true; };
    }, [page, status, searchQuery, langCode]);

    // Update KPI titles when language changes (without API call)
    React.useEffect(() => {
      if (kpis.length > 0) {
        setKpis(prevItems => [
          { ...prevItems[0], title: t("totalUsers") },
          { ...prevItems[1], title: t("activeUsers") },
          { ...prevItems[2], title: t("inactiveUsers") },
        ]);
      }
    }, [selectedLanguage]);
  
    // Pagination logic
    const totalPages = Math.ceil(totalCount / pageSize);
  
    // Map API users to table rows
    const rows = users.map(u => ({
      ...u,
      status: u.is_active === 1 ? t("active") : t("inactive"),
      // SECURITY: Removed external avatar URL to prevent leaking user emails to third-party services
      // avatar: `https://i.pravatar.cc/48?u=${u.email}`,
    }));
  
    return (
      <div className="p-6 space-y-6 h-full overflow-y-auto bg-[#F6F8F9] rounded-lg" style={{ scrollbarWidth: 'none' }}>
        <h2 className="text-2xl font-semibold">{t("users")}</h2>
        <div>
          <KpiGrid items={kpis} />
        </div>
        <div className="border border-gray-200 bg-white relative">
          <div className="flex flex-col gap-3 sm:gap-4 lg:flex-row lg:items-center lg:justify-between px-4 sm:px-6 py-3 sm:py-4 border-b border-gray-200">
            <h3 className="text-xl font-semibold">{t("usersList")}</h3>
            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2 sm:gap-3 flex-shrink-0 w-full lg:w-auto">
              {/* Search input */}
              <div className="relative w-full sm:w-48">
                <input
                  type="text"
                  placeholder={t("EnteruserID")}
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="pl-3 pr-10 py-2 rounded-full border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-[#1B8EA6] w-full"
                />
                <button
                  className="absolute right-1 top-1/2 -translate-y-1/2 p-1.5 rounded-full bg-[#083F4B] text-white hover:opacity-95"
                  onClick={() => {
                    // Trigger search/filter
                    setPage(1);
                  }}
                >
                  <FiSearch className="w-4 h-4" />
                </button>
              </div>

              <button
                className="inline-flex items-center justify-center gap-2 rounded-full bg-[#083F4B] text-white px-4 py-2 text-sm hover:opacity-95 whitespace-nowrap disabled:opacity-50 disabled:cursor-not-allowed"
                disabled={users.length === 0}
                onClick={async () => {
                  const safeStatus = (status || "all").toString().trim();
                  const safeQuery = (searchQuery || "")
                    .trim()
                    .replace(/[^a-z0-9]+/gi, "_")
                    .replace(/^_+|_+$/g, "")
                    .toLowerCase();
                  const nameParts = ["users_export"];
                  if (safeStatus && safeStatus !== "all") nameParts.push(safeStatus);
                  if (safeQuery) nameParts.push(safeQuery);
                  const downloadName = `${nameParts.join("_")}.xlsx`;
                  await getUsers({
                    status,
                    sort: 'name_asc',
                    limit: pageSize,
                    offset: (page - 1) * pageSize,
                    adminEmail: adminEmail,
                    exportCsv: true,
                    lang: langCode,
                    q: searchQuery.trim() || undefined,
                    fileName: downloadName,
                  });
                }}
              >
                <GoDownload className="text-base" aria-hidden="true" />
                {t("exportButton")}
              </button>

              {/* Status dropdown */}
              <div className="relative w-full sm:w-auto">
                <button
                  type="button"
                  className="appearance-none pr-9 pl-4 py-2 rounded-full border border-gray-300 text-sm text-slate-700 flex items-center gap-2 w-full sm:w-auto whitespace-nowrap"
                  onClick={() => setStatusDropdownOpen(o => !o)}
                >
                  <span>{t("status")}: {status === 'all' ? t("all") : status === 'active' ? t("active") : t("inactive")}</span>
                </button>
                <CustomDropdown
                  open={statusDropdownOpen}
                  options={[
                    { value: 'all', label: t("all") },
                    { value: 'active', label: t("active") },
                    { value: 'inactive', label: t("inactive") },
                  ]}
                  onSelect={(val) => { setStatus(val as any); setPage(1); }}
                  onClose={() => setStatusDropdownOpen(false)}
                />
              </div>
            </div>
          </div>
          <div>
            <DataTable
              columns={usersColumns}
              rows={rows}
              initialSort={{ key: "name", dir: "asc" }}
              defaultPageSize={pageSize}
              onExport={() => {}}
              pageSizeOptions={[20]}
              noDataText={t("noDataAvailable")}
              // Custom pagination
              page={page}
              setPage={setPage}
              totalPages={totalPages}
            />
          </div>
          {loading && (
            <div className="absolute inset-0 flex items-center justify-center bg-white bg-opacity-60 z-50">
              <Loader message={t("loadingUsers")} />
            </div>
          )}
        </div>
      </div>
    );
  }
  
  export default Users;
