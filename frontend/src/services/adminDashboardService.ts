// Users API (for /admin/users)
export interface UserApi {
  id: number;
  name: string;
  email: string;
  is_active: number;
  conversations: number;
}

export interface GetUsersParams {
  status?: string; // e.g. 'active'
  limit?: number;
  offset?: number;
  adminEmail: string;
}

export interface GetUsersResponse {
  total_count: number;
  limit: number;
  offset: number;
  items: UserApi[];
}

export async function getUsers(params: GetUsersParams): Promise<GetUsersResponse> {
  const {
    status = 'active',
    limit = 20,
    offset = 0,
    adminEmail,
  } = params;
  const url = `${API_BASE_URL}/admin/users?status=${status}&limit=${limit}&offset=${offset}`;
  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  if (!res.ok) throw new Error(`Failed to fetch users: ${res.status}`);
  return await res.json();
}
// Dashboard summary API
export interface DashboardSummaryParams {
  view: string;
  year: number;
  month: number;
  lang: string;
  active_window_seconds?: number;
}

export interface DashboardSummaryResponse {
  window: any;
  tiles: {
    total_users: number;
    active_users: number;
    chats: number;
    understood_pct: number;
    positive_ratings: number;
  };
  series: {
    chats: Array<{ label: string; value: number }>;
    new_users: Array<{ label: string; value: number }>;
    understood_vs_mis: Array<{ label: string; understood: number; misunderstood: number }>;
    top_queries: Array<{ label: string; value: number }>;
  };
}

export async function getDashboardSummary(params: DashboardSummaryParams): Promise<DashboardSummaryResponse> {
  const {
    view,
    year,
    month,
    lang,
    active_window_seconds = 15,
  } = params;
  const url = `${API_BASE_URL}/insights/summary?view=${view}&year=${year}&month=${month}&lang=${lang}&active_window_seconds=${active_window_seconds}`;
  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': 'user10@example.com',
    },
  });
  if (!res.ok) throw new Error(`Failed to fetch dashboard summary: ${res.status}`);
  return await res.json();
}
// Renamed from membersService to adminDashboardService
// const API_BASE_URL = process.env.NODE_ENV === "development"
//   ? "http://192.168.100.205:8000"
//   : "/api";

const API_BASE_URL = process.env.NODE_ENV === "development"
  ? "http://localhost:8000"
  : "/api";

export interface MemberApi {
  id: string;
  name: string;
  email: string;
  avatar?: string;
  role?: string;
  is_active?: boolean;
  added_utc?: string;
}

export interface GetMembersParams {
  only_active?: number;
  limit?: number;
  offset?: number;
  sort?: string;
  order?: string;
  adminEmail: string;
}

export interface GetMembersResponse {
  total_count: number;
  limit: number;
  offset: number;
  items: MemberApi[];
}

export async function getMembers(params: GetMembersParams): Promise<GetMembersResponse | MemberApi[]> {
  const {
    only_active = 0,
    limit = 20,
    offset = 0,
    sort = 'added_utc',
    order = 'desc',
    adminEmail,
  } = params;

  const url = `${API_BASE_URL}/admin/members?only_active=${only_active}&limit=${limit}&offset=${offset}&sort=${sort}&order=${order}`;

  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });

  if (!res.ok) throw new Error(`Failed to fetch members: ${res.status}`);
  const data = await res.json();
  // Prefer new response shape { total_count, limit, offset, items }
  if (data && typeof data === 'object' && 'items' in data) {
    return data as GetMembersResponse;
  }
  // Backward compatibility: API returned array
  return (Array.isArray(data) ? data : []) as MemberApi[];
}

export interface AddMemberParams {
  name: string;
  email: string;
  role: string;
  adminEmail: string;
}

export interface AddMemberResponse {
  ok: boolean;
  created: boolean;
  item: MemberApi;
}

export async function addMember(params: AddMemberParams): Promise<AddMemberResponse> {
  const { name, email, role, adminEmail } = params;
  const url = `${API_BASE_URL}/admin/members`;
  const res = await fetch(url, {
    method: 'POST',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ name, email, role }),
  });
  if (!res.ok) {
    // Try to surface backend error details like { detail: "email_already_exists" }
    let detail = '';
    try {
      const err = await res.json();
      detail = err?.detail || '';
    } catch (_) {}
    const e = new Error(detail || `Failed to add member: ${res.status}`) as Error & { code?: string };
    if (detail) e.code = detail;
    throw e;
  }
  const data = await res.json();
  return data;
}

export async function updateMemberStatus({ id, is_active, adminEmail }: { id: string | number; is_active: number; adminEmail: string }): Promise<MemberApi> {
  const url = `${API_BASE_URL}/admin/members/${id}/status`;
  const res = await fetch(url, {
    method: 'PUT',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ is_active }),
  });
  if (!res.ok) throw new Error(`Failed to update member status: ${res.status}`);
  const data = await res.json();
  return data.item || data;
}