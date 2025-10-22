import React, { useEffect, useState } from "react";
import { FaUsers, FaUserCheck, FaUserTimes, FaUserPlus } from "react-icons/fa";
import { GoDownload } from "react-icons/go";
import KpiGrid, { KpiItem } from "./components/KpiGrid";
import CustomDropdown from "./components/CustomDropdown";
import DataTable from "./components/DataTable";
import Loader from "./components/Loader";
import { getUsers, GetUsersResponse, UserApi } from "../../services/adminDashboardService";
import { useTranslation } from "@/utils/translations";
import { getAdminEmail } from "@/utils/sessionStorage";
import { useAdminLanguage } from "../../contexts/AdminLanguageContext";

// Helper to map is_active to status string
function getStatus(is_active: number, t: (key: string) => string) {
  return is_active === 1 ? t("active") : t("inactive");
}

// small shared badge (kept here per your ask)
function StatusBadge({ status }) {
  const styles = {
    Active: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    Inactive: "bg-red-50 text-red-700 ring-red-200",
    New: "bg-amber-50 text-amber-700 ring-amber-200",
  };
  const dot = {
    Active: "bg-emerald-500",
    Inactive: "bg-red-500",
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
    const [users, setUsers] = useState<UserApi[]>([]);
    const [totalCount, setTotalCount] = useState(0);
    const [loading, setLoading] = useState(false);
    const [page, setPage] = useState(1);
    const pageSize = 20;
    const [status, setStatus] = useState<'all' | 'active' | 'inactive'>('all');
    const [statusDropdownOpen, setStatusDropdownOpen] = useState(false);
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
        render: (row) => <StatusBadge status={row.status} />,
        sortValue: (row) => row.status,
      },
    ];
  
    useEffect(() => {
      let ignore = false;
      async function fetchUsers() {
        setLoading(true);
        try {
          const res = await getUsers({ status, sort: 'name_asc', limit: pageSize, offset: (page - 1) * pageSize, adminEmail: adminEmail });
          if (ignore) return;
          setUsers(res.items);
          setTotalCount(res.total_count);
          // KPIs: total users, active users, inactive users, new users (dummy for now)
          setKpis([
            { title: t("totalUsers"), value: String(res.total_count), icon: <FaUsers color="#1B8EA6" /> },
            { title: t("activeUsers"), value: String(res.total_active_count), icon: <FaUserCheck color="#1B8EA6" /> },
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
    }, [page, status]);

    // Update KPI titles when language changes (without API call)
    React.useEffect(() => {
      if (kpis.length > 0) {
        setKpis(prevItems => [
          { ...prevItems[0], title: t("totalUsers") },
          { ...prevItems[1], title: t("activeUsers") },
          { ...prevItems[2], title: t("inactiveUsers") },
        ]);
      }
    }, [selectedLanguage, t]);
  
    // Pagination logic
    const totalPages = Math.ceil(totalCount / pageSize);
  
    // Map API users to table rows
    const rows = users.map(u => ({
      ...u,
      status: getStatus(u.is_active, t),
      avatar: `https://i.pravatar.cc/48?u=${u.email}`,
    }));
  
    return (
      <div className="p-6 bg-white space-y-6 h-full overflow-y-auto bg-[#F6F8F9] rounded-lg" style={{ scrollbarWidth: 'none' }}>
        <h2 className="text-2xl font-semibold">{t("users")}</h2>
        <div>
          <KpiGrid items={kpis} />
        </div>
        <div className="border border-gray-200 bg-white relative">
          <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between px-6 py-4 border-b border-gray-200">
            <h3 className="text-xl font-semibold">{t("usersList")}</h3>
            <div className="flex items-center gap-3">
              <button
                className="inline-flex items-center gap-2 rounded-full bg-[#083F4B] text-white px-4 py-2 text-sm hover:opacity-95"
                onClick={async () => {
                  await getUsers({ status, sort: 'name_asc', limit: pageSize, offset: (page - 1) * pageSize, adminEmail: adminEmail, exportCsv: true });
                }}
              >
                <GoDownload className="text-base" aria-hidden="true" />
                {t("export")}
              </button>

              {/* Status dropdown */}
              <div className="relative">
                <button
                  type="button"
                  className="appearance-none pr-9 pl-4 py-2 rounded-full border border-gray-300 text-sm text-slate-700 flex items-center gap-2"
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
