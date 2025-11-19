// src/features/members/Members.tsx
import React, { useEffect, useState } from "react";
import { FiSearch } from "react-icons/fi";
import DataTable from "./components/DataTable";
import Loader from "./components/Loader";
import MembersModal from "../../features/members/MembersModal";
import Snackbar from "./components/Snackbar";
import { getMembers, addMember, MemberApi, updateMemberStatus, updateMemberRole } from "../../services/adminDashboardService";
import { useTranslation } from "@/utils/translations";
import { getAdminEmail, getUserRole } from "@/utils/sessionStorage";
import { useAdminLanguage } from "../../contexts/AdminLanguageContext";

type Member = MemberApi;

const Members: React.FC = () => {
  const { selectedLanguage } = useAdminLanguage();
  const { t } = useTranslation(selectedLanguage);
  const [members, setMembers] = useState<Member[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [snackbar, setSnackbar] = useState<{ open: boolean; message: string; variant?: "success" | "error" | "info" }>({ open: false, message: "" });
  const [totalCount, setTotalCount] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 20;
  const [searchQuery, setSearchQuery] = useState("");

  // ✅ Track which row's action menu is open (at most one)
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);
  const [menuPosition, setMenuPosition] = useState<'top' | 'bottom'>('bottom');

  // Get admin email from sessionStorage
  const adminEmail = getAdminEmail();

  // Track user role as state to handle updates after page refresh
  const [userRole, setUserRole] = useState<string>(getUserRole());

  // Update userRole when sessionStorage changes (after auth check completes)
  useEffect(() => {
    const checkRole = () => {
      const currentRole = getUserRole();
      if (currentRole !== userRole) {
        setUserRole(currentRole);
      }
    };

    // Check immediately
    checkRole();

    // Also check periodically for a short time after mount (to catch async auth updates)
    const interval = setInterval(checkRole, 100);
    const timeout = setTimeout(() => clearInterval(interval), 2000);

    return () => {
      clearInterval(interval);
      clearTimeout(timeout);
    };
  }, [userRole]);

  // Fetch members with pagination and search
  useEffect(() => {
    let ignore = false;
    async function fetchMembersPage() {
      setLoading(true);
      try {
        const res: any = await getMembers({
          only_active: 0,
          limit: pageSize,
          offset: (page - 1) * pageSize,
          sort: "added_utc",
          order: "desc",
          adminEmail: adminEmail,
          q: searchQuery.trim() || undefined,
        });
        if (ignore) return;
        // Expecting shape: { items, total_count }
        if (res && Array.isArray(res.items)) {
          setMembers(res.items);
          setTotalCount(Number(res.total_count) || 0);
        } else if (Array.isArray(res)) {
          // backward compatibility if API returns array
          setMembers(res);
          setTotalCount(res.length);
        } else {
          setMembers([]);
          setTotalCount(0);
        }
      } catch (err: any) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    }
    fetchMembersPage();

    return () => {
      ignore = true;
    };
  }, [page, searchQuery]);

  // Close menus on outside click or Esc
  useEffect(() => {
    const onDocClick = () => setOpenMenuId(null);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpenMenuId(null);
    };
    document.addEventListener("click", onDocClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("click", onDocClick);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  const handleAdd = async (name: string, email: string, role: string) => {
    // Validate user role
    if (userRole !== 'super_admin') {
      setSnackbar({ open: true, message: t('memberMessage'), variant: "error" });
      return;
    }

    // Show loader for the whole add + refetch cycle (match Conversations pattern)
    setLoading(true);
    setError(null);
    try {
      const response = await addMember({ name, email, role, adminEmail });

      // Consider either { ok: true, ... } or { item: {...} } as success
      const isSuccess = !!(response && (response.ok || response.item));
      if (!isSuccess) {
        throw new Error("Failed to add member");
      }

      // Optimistic insert if item is returned
      if (response.item) {
        setMembers((prev) => [response.item, ...prev]);
      }

      setSnackbar({ open: true, message: "Member added successfully", variant: "success" });

      // Now refetch the current page
      try {
        const res: any = await getMembers({
          only_active: 0,
          limit: pageSize,
          offset: (page - 1) * pageSize,
          sort: "added_utc",
          order: "desc",
          adminEmail,
        });
        if (res && Array.isArray(res.items)) {
          setMembers(res.items);
          setTotalCount(Number(res.total_count) || 0);
        } else if (Array.isArray(res)) {
          setMembers(res);
          setTotalCount(res.length);
        }
      } finally {
        // handled in outer finally
      }
    } catch (err: any) {
      const code = err?.code || err?.message;
      const errorMessage = typeof err?.message === 'string' ? err.message.toLowerCase() : '';

      if (code === "email_already_exists") {
        setSnackbar({ open: true, message: "Email ID already exists", variant: "error" });
      } else if (errorMessage.includes('forbidden') || errorMessage.includes('super_admin')) {
        setSnackbar({ open: true, message: t('memberMessage'), variant: "error" });
      } else {
        setSnackbar({ open: true, message: err.message || "Failed to add member", variant: "error" });
      }
    } finally {
      setLoading(false);
    }
  };

  // toggle active flag for a member using PATCH API
  const toggleActive = async (id: string, currentActive: boolean) => {
    setLoading(true);
    setError(null);
    try {
      const is_active = currentActive ? 0 : 1;
      const updated = await updateMemberStatus({ id, is_active, adminEmail, language: selectedLanguage });
      setMembers((prev) => prev.map((m) => (m.id === id ? { ...m, ...updated } : m)));
      const successMessage = selectedLanguage === 'Japanese'
        ? 'メンバーステータスが正常に更新されました'
        : 'Member status updated successfully';
      setSnackbar({ open: true, message: successMessage, variant: "success" });
    } catch (err: any) {
      const fallbackMessage = selectedLanguage === 'Japanese'
        ? 'メンバーステータスの更新に失敗しました'
        : 'Failed to update member status';
      setSnackbar({ open: true, message: err.message || fallbackMessage, variant: "error" });
    } finally {
      setLoading(false);
    }
  };

  // Update member role
  const changeRole = async (id: string, newRole: string) => {
    setLoading(true);
    setError(null);
    try {
      const updated = await updateMemberRole({ id, role: newRole, adminEmail });
      setMembers((prev) => prev.map((m) => (m.id === id ? { ...m, ...updated } : m)));
      setSnackbar({ open: true, message: t('Memberrole'), variant: "success" });
    } catch (err: any) {
      const errorMessage = typeof err?.message === 'string' ? err.message.toLowerCase() : '';
      if (errorMessage.includes('forbidden') || errorMessage.includes('super_admin')) {
        setSnackbar({ open: true, message: t('memberMessage'), variant: "error" });
      } else if (errorMessage.includes('cannot modify your own role') || errorMessage.includes('own role')) {
        setSnackbar({ open: true, message: t('roleModify'), variant: "error" });
      } else {
        setSnackbar({ open: true, message: err.message || "Failed to update member role", variant: "error" });
      }
    } finally {
      setLoading(false);
    }
  };

  // Base columns without Action
  const baseColumns = [
    {
      key: "name",
      header: t("membersName"),
      width: "min-w-[240px]",

      render: (row: Member) => (
        <div className="flex items-center gap-3">
          {/* <img src={row.avatar} alt={row.name} className="h-9 w-9 rounded-full object-cover" /> */}
          <span className="text-[15px] font-medium text-gray-800">{row.name}</span>
        </div>
      ),
      sortValue: (row: Member) => row.name.toLowerCase(),
    },
    {
      key: "email",
      header: t("emailId"),
      width: "min-w-[280px]",
      render: (row: Member) => (
        <a className="text-gray-800 hover:underline">
          {row.email}
        </a>
      ),
      sortValue: (row: Member) => row.email.toLowerCase(),
    },
    {
      key: "is_active",
      header: t("status"),
      width: "min-w-[180px]",
      render: (row: Member) => (
        <span
          className={
            `inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm ring-1 ` +
            (row.is_active
              ? "bg-emerald-50 text-emerald-700 ring-emerald-200"
              : "bg-red-50 text-red-700 ring-red-200")
          }
        >
          <span
            className={
              `inline-block w-2 h-2 rounded-full ` +
              (row.is_active ? "bg-emerald-500" : "bg-red-500")
            }
          ></span>
          {row.is_active ? t("active") : t("inactive")}
        </span>
      )
    },
    {
      key: "role",
      header: t("role"),
      width: "min-w-[120px]",
      render: (row: Member) => {
        const roleMap: Record<string, string> = {
          super_admin: t("superAdmin"),
          admin: t("admin"),
          member: t("member"),
        };

      return (
        <span className="text-sm text-gray-700">
          {roleMap[row.role] || row.role}
        </span>
      );
    },

      sortValue: (row: Member) => row.role.toLowerCase(),
    },
  ];

  // Action column - only for super_admin
  const actionColumn = {
    key: "action",
    header: t("action"),
    width: "min-w-[120px]",
    align: "text-right",
    render: (row: Member) => {
      const isOpen = openMenuId === row.id;
      return (
        <div className="relative inline-block text-left" onClick={(e) => e.stopPropagation()}>
          <button
            type="button"
            aria-haspopup="menu"
            aria-expanded={isOpen}
            title="Actions"
            className="inline-flex h-9 w-9 items-center justify-center rounded-full text-[#0A3F49] hover:bg-gray-100"
            onClick={(e) => {
              const rect = e.currentTarget.getBoundingClientRect();
              const spaceBelow = window.innerHeight - rect.bottom;
              const spaceAbove = rect.top;

              // If less than 300px space below and more space above, show menu on top
              if (spaceBelow < 300 && spaceAbove > spaceBelow) {
                setMenuPosition('top');
              } else {
                setMenuPosition('bottom');
              }

              setOpenMenuId((prev) => (prev === row.id ? null : row.id));
            }}
          >
            ⋮
          </button>
          {isOpen && (
            <div
              role="menu"
              className={`absolute right-0 w-52 rounded-md bg-white shadow-lg ring-1 ring-black ring-opacity-5 z-10 ${
                menuPosition === 'top'
                  ? 'bottom-full mb-2 origin-bottom-right'
                  : 'top-full mt-2 origin-top-right'
              }`}
            >
              <div className="py-1">
                {/* Status Toggle */}
                <button
                  role="menuitem"
                  className={
                    `w-full text-left px-4 py-2 text-sm hover:bg-gray-50 ` +
                    (row.is_active
                      ? "text-red-700"
                      : "text-emerald-700")
                  }
                  onClick={async () => {
                    await toggleActive(row.id, row.is_active);
                    setOpenMenuId(null);
                  }}
                >
                  {row.is_active ? `⊘ ${t('inactive')}` : `✓ ${t('active')}`}
                </button>

                <div className="border-t border-gray-100 my-1"></div>

                {/* Role Change Section */}
                <div className="px-4 py-1 text-xs text-gray-500 font-semibold">Change Role</div>

                {row.role !== 'member' && (
                  <button
                    role="menuitem"
                    className="w-full text-left px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
                    onClick={async () => {
                      await changeRole(row.id, 'member');
                      setOpenMenuId(null);
                    }}
                  >
                    {t('member')}
                  </button>
                )}

                {row.role !== 'admin' && (
                  <button
                    role="menuitem"
                    className="w-full text-left px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
                    onClick={async () => {
                      await changeRole(row.id, 'admin');
                      setOpenMenuId(null);
                    }}
                  >
                    {t('admin')}
                  </button>
                )}

                {row.role !== 'super_admin' && (
                  <button
                    role="menuitem"
                    className="w-full text-left px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
                    onClick={async () => {
                      await changeRole(row.id, 'super_admin');
                      setOpenMenuId(null);
                    }}
                  >
                    {t('superAdmin')}
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      );
    },
    sortValue: () => "",
  };

  // Conditionally include Action column only for super_admin
  const columns = userRole === 'super_admin' ? [...baseColumns, actionColumn] : baseColumns;

  const trigger = userRole === 'super_admin' ? (
    <button
      type="button"
      className="inline-flex items-center gap-2 rounded-full bg-[#083F4B] text-white px-5 py-2.5 text-sm hover:opacity-95"
    >
      <span className="text-base leading-none">＋</span> {t("addNewMember")}
    </button>
  ) : null;

  return (
    <div className="p-6 h-full overflow-y-auto bg-white rounded-lg" style={{ scrollbarWidth: "none" }}>
      <div className="rounded-2xl border border-gray-200 bg-white">
        {/* Header row */}
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between px-6 py-5">
          <h2 className="text-2xl font-semibold">{t("members")}</h2>
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 w-full md:w-auto">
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
            {trigger && <MembersModal trigger={trigger} onAdd={handleAdd} selectedLanguage={selectedLanguage} />}
          </div>
        </div>


        {/* Loader and error */}
        {error && <div className="px-6 py-2 text-red-500 text-center">{error}</div>}
        <Snackbar
          open={snackbar.open}
          message={snackbar.message}
          variant={snackbar.variant}
          onClose={() => setSnackbar({ open: false, message: "" })}
        />

        {/* Table */}
        <div>
          <DataTable
            columns={columns}
            rows={members}
            initialSort={{ key: "name", dir: "asc" }}
            defaultPageSize={pageSize}
            onExport={{}}
            // Controlled pagination (server-side)
            page={page}
            setPage={setPage}
            totalPages={Math.max(1, Math.ceil(totalCount / pageSize))}
          />
        </div>
      </div>
      {loading && <Loader message={t("loading")} fullscreen />}
    </div>
  );
};

export default Members;
