// src/features/members/Members.tsx
import React, { useEffect, useState } from "react";
import DataTable from "./components/DataTable";
import Loader from "./components/Loader";
import MembersModal from "../../features/members/MembersModal";
import Snackbar from "./components/Snackbar";
import { getMembers, addMember, MemberApi, updateMemberStatus } from "../../services/adminDashboardService";

type Member = MemberApi;

const Members: React.FC = () => {
  const [members, setMembers] = useState<Member[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [snackbar, setSnackbar] = useState<{ open: boolean; message: string; variant?: "success" | "error" | "info" }>({ open: false, message: "" });
  const [totalCount, setTotalCount] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 20;

  // ✅ Track which row's action menu is open (at most one)
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);

  // Fetch members with pagination
  useEffect(() => {
    let ignore = false;
    setLoading(true);
    getMembers({
      only_active: 0,
      limit: pageSize,
      offset: (page - 1) * pageSize,
      sort: "added_utc",
      order: "desc",
      adminEmail: "user10@example.com", // TODO: replace with actual admin email
    })
      .then((res: any) => {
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
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));

    return () => {
      ignore = true;
    };
  }, [page]);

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
    setLoading(true);
    setError(null);
    try {
      const adminEmail = "user10@example.com";
      const response = await addMember({ name, email, role, adminEmail });
      // Directly ingest the new member from response
      if (response && response.item) {
        setMembers((prev) => [response.item, ...prev]);
        setSnackbar({ open: true, message: "Member added successfully", variant: "success" });
      }
    } catch (err: any) {
      const code = err?.code || err?.message;
      if (code === "email_already_exists") {
        setSnackbar({ open: true, message: "Email ID already exists", variant: "error" });
      } else {
        setError(err.message);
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
      const adminEmail = "user10@example.com";
      const is_active = currentActive ? 0 : 1;
      const updated = await updateMemberStatus({ id, is_active, adminEmail });
      setMembers((prev) => prev.map((m) => (m.id === id ? { ...m, ...updated } : m)));
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const columns = [
    {
      key: "name",
      header: "Member’s Name",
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
      header: "Email ID",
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
      header: "Status",
      width: "min-w-[120px]",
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
          {row.is_active ? "Active" : "Inactive"}
        </span>
      )
    },
    {
      key: "role",
      header: "Role",
      width: "min-w-[120px]",
      render: (row: Member) => {
        const roleMap: Record<string, string> = {
          super_admin: "Super Admin",
          admin: "Admin",
          member: "Member",
        };

      return (
        <span className="text-sm text-gray-700">
          {roleMap[row.role] || row.role}
        </span>
      );
    },

      sortValue: (row: Member) => row.role.toLowerCase(),
    },
    {
      key: "action",
      header: "Action",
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
              onClick={() => setOpenMenuId((prev) => (prev === row.id ? null : row.id))}
            >
              ⋮
            </button>
            {isOpen && (
              <div
                role="menu"
                className="absolute right-0 bottom-full mb-2 w-44 origin-bottom-right rounded-md bg-white shadow-lg ring-1 ring-black ring-opacity-5 z-10"
              >
                <div className="">
                  <button
                    role="menuitem"
                    className={
                      `w-full text-left inline-flex items-center gap-2 px-3 py-2 text-sm ring-1 font-semibold ` +
                      (row.is_active
                        ? "bg-red-50 text-red-700 ring-red-200 hover:bg-red-100"
                        : "bg-emerald-50 text-emerald-700 ring-emerald-200 hover:bg-emerald-100")
                    }
                    onClick={async () => {
                      await toggleActive(row.id, row.is_active);
                      setOpenMenuId(null); // close after action
                    }}
                  >
                    {row.is_active ? "Inactive" : "Active"}
                  </button>
                </div>
              </div>
            )}
          </div>
        );
      },
      sortValue: () => "",
    },
  ];

  const trigger = (
    <button
      type="button"
      className="inline-flex items-center gap-2 rounded-full bg-[#083F4B] text-white px-5 py-2.5 text-sm hover:opacity-95"
    >
      <span className="text-base leading-none">＋</span> Add New Member
    </button>
  );

  return (
    <div className="p-6 h-full overflow-y-auto bg-white rounded-lg" style={{ scrollbarWidth: "none" }}>
      <div className="rounded-2xl border border-gray-200 bg-white">
        {/* Header row */}
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between px-6 py-5">
          <h2 className="text-2xl font-semibold">Members</h2>
          <MembersModal trigger={trigger} onAdd={handleAdd} />
        </div>


        {/* Loader and error */}
  {loading && <Loader />}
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
    </div>
  );
};

export default Members;
