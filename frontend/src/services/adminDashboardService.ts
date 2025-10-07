// Renamed from membersService to adminDashboardService
const API_BASE_URL = process.env.NODE_ENV === "development"
  ? "http://192.168.100.205:8000"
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

export async function getMembers(params: GetMembersParams): Promise<MemberApi[]> {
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
  return data.items || [];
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
  if (!res.ok) throw new Error(`Failed to add member: ${res.status}`);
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