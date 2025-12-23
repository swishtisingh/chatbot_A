// Users API (for /admin/users)
export interface UserApi {
  id: number;
  name: string;
  email: string;
  is_active: number;
  conversations: number;
}

export interface GetUsersParams {
  status?: 'all' | 'active' | 'inactive';
  sort?: 'name_asc' | 'name_desc' | string;
  limit?: number;
  offset?: number;
  adminEmail: string;
  exportCsv?: boolean;
  q?: string;
  lang?: string;
  fileName?: string;
}

export interface GetUsersResponse {
  total_count: number;
  limit: number;
  offset: number;
  items: UserApi[];
  total_active_count: number;
  total_inActive_count: number;
}

export async function getUsers(params: GetUsersParams): Promise<GetUsersResponse> {
  const {
    status = 'all',
    sort = 'name_asc',
    limit = 20,
    offset = 0,
    adminEmail,
    exportCsv = false,
    q,
    lang,
    fileName,
  } = params;
  const exportParam = exportCsv ? `&export=1` : '&export=0';
  const searchParam = q ? `&q=${encodeURIComponent(q)}` : '';
  const langParam = lang ? `&lang=${encodeURIComponent(lang)}` : '';
  const url = `${API_BASE_URL}/admin/users?status=${status}&sort=${sort}&limit=${limit}&offset=${offset}${exportParam}${searchParam}${langParam}`;
  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  if (!res.ok) throw new Error(`Failed to fetch users: ${res.status}`);
  if (exportCsv) {
    const blob = await res.blob();
    const urlObject = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = urlObject;
    const disposition = res.headers.get('content-disposition') || '';
    const match = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(disposition || '');
    const defaultName = decodeURIComponent(match?.[1] || match?.[2] || 'users_export.xlsx');
    a.download = fileName || defaultName;
    a.click();
    URL.revokeObjectURL(urlObject);
    // Return an empty shell for typing convenience when exporting
    return { total_count: 0, limit, offset, items: [] } as GetUsersResponse;
  }
  return await res.json();
}
// Dashboard summary API
export interface DashboardSummaryParams {
  view: string;
  year: number;
  month: number;
  lang: string;
  week?: number;
  active_window_seconds?: number;
  adminEmail: string;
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
    week,
    active_window_seconds = 15,
    adminEmail,
  } = params;

  if (!adminEmail) {
    throw new Error('Admin email is required');
  }
  const weekPart = typeof week === 'number' ? `&week=${week}` : '';
  const monthPart = typeof month === 'number' ? `&month=${month}` : '';
  const url = `${API_BASE_URL}/insights/summary?view=${view}&year=${year}${monthPart}${weekPart}&lang=${lang}&active_window_seconds=${active_window_seconds}`;
  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  if (!res.ok) throw new Error(`Failed to fetch dashboard summary: ${res.status}`);
  return await res.json();
}

// --- Admin Insights (port 8010) ---
interface AdminInsightsParams extends DashboardSummaryParams {
  adminEmail: string;
}

// Calls the insights summary on port 8010 (non-download), mainly to mirror provided curl
export async function getDashboardSummary8010(params: AdminInsightsParams): Promise<DashboardSummaryResponse> {
  const {
    view,
    year,
    month,
    lang,
    week,
    active_window_seconds = 15,
    adminEmail,
  } = params;
  const weekPart = typeof week === 'number' ? `&week=${week}` : '';
  const monthPart = typeof month === 'number' ? `&month=${month}` : '';
  const url = `${API_BASE_URL}/insights/summary?view=${view}&year=${year}${monthPart}${weekPart}&lang=${lang}&active_window_seconds=${active_window_seconds}`;
  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  if (!res.ok) throw new Error(`Failed to fetch dashboard summary (8010): ${res.status}`);
  return await res.json();
}

// Triggers a download of Top Queries from insights summary (port 8010) using download=top
export async function exportTopQueries8010(params: AdminInsightsParams & { fileName?: string; countHeader?: string }): Promise<void> {
  const {
    view,
    year,
    month,
    lang,
    week,
    active_window_seconds = 120,
    adminEmail,
    fileName,
    countHeader,
  } = params;
  const weekPart = typeof week === 'number' ? `&week=${week}` : '';
  const monthPart = typeof month === 'number' ? `&month=${month}` : '';
  const url = `${API_BASE_URL}/insights/summary?view=${view}&year=${year}${monthPart}${weekPart}&lang=${lang}&active_window_seconds=${active_window_seconds}&download=top`;
  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  if (!res.ok) throw new Error(`Failed to export top queries (8010): ${res.status}`);
  const disposition = res.headers.get('content-disposition') || '';
  const defaultName = 'top_queries.xlsx';
  const match = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(disposition || '');
  const resolvedName = fileName || decodeURIComponent(match?.[1] || match?.[2] || defaultName);
  const originalBlob = await res.blob();
  let downloadBlob = originalBlob;

  // Optionally localize the Count header for CSV downloads only.
  if (countHeader && /\.csv$/i.test(resolvedName)) {
    try {
      const text = await originalBlob.text();
      const lines = text.split(/\r?\n/);
      if (lines.length > 0 && /count/i.test(lines[0])) {
        lines[0] = lines[0].replace(/count/ig, countHeader);
        downloadBlob = new Blob([lines.join("\n")], { type: 'text/csv;charset=utf-8' });
      }
    } catch (_) {
      downloadBlob = originalBlob;
    }
  }

  const urlObject = URL.createObjectURL(downloadBlob);
  const a = document.createElement('a');
  a.href = urlObject;
  a.download = resolvedName;
  a.click();
  URL.revokeObjectURL(urlObject);
}

// Renamed from membersService to adminDashboardService
const API_BASE_URL = process.env.NODE_ENV === "development"
  ? "http://127.0.0.1:8000"
  : "/api";

// Some admin endpoints are exposed by a different service on port 8001
const ADMIN_API2_BASE_URL = process.env.NODE_ENV === "development"
  ? "http://127.0.0.1:8000"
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
  q?: string;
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
    q,
  } = params;

  const searchParam = q ? `&q=${encodeURIComponent(q)}` : '';
  const url = `${API_BASE_URL}/admin/members?only_active=${only_active}&limit=${limit}&offset=${offset}&sort=${sort}&order=${order}${searchParam}`;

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

// Conversations / Chats Admin APIs
export interface GetAllChatsResponse {
  page: number;
  page_size: number;
  total_pages: number;
  total_sessions: number;
  data: Array<{
    id: string | number;
    title?: string;
    created_at?: string;
    positive_ratings?: number;
    negative_ratings?: number;
    failed_message_count?: number;
    session_id?: string;
    session_date?: string;
    positive_feedback?: number;
    negative_feedback?: number;
  }>;
}

// export async function getAllChats({ page = 1, page_size = 10, adminEmail }: { page?: number; page_size?: number; adminEmail: string }): Promise<GetAllChatsResponse> {
//   const url = `${API_BASE_URL}/admin/allchats?page=${page}&page_size=${page_size}`;
//   const res = await fetch(url, {
//     method: 'GET',
//     headers: {
//       'accept': 'application/json',
//       'x-admin-email': adminEmail,
//     },
//   });
//   if (!res.ok) throw new Error(`Failed to fetch chats: ${res.status}`);
//   return await res.json();
// }

// 8010 variant with user_id and date range
export async function getAllChats({ page = 1, page_size = 10, adminEmail, user_id, from_date, to_date, lang = 'all' }: { page?: number; page_size?: number; adminEmail: string; user_id?: string | number; from_date?: string; to_date?: string; lang?: string }): Promise<GetAllChatsResponse> {
  const userIdPart = user_id ? `&user_id=${encodeURIComponent(String(user_id))}` : '';
  const fromPart = from_date ? `&from_date=${encodeURIComponent(from_date)}` : '';
  const toPart = to_date ? `&to_date=${encodeURIComponent(to_date)}` : '';
  const langPart = lang ? `&lang=${encodeURIComponent(lang)}` : '';
  const url = `${API_BASE_URL}/admin/allchats?page=${page}&page_size=${page_size}${userIdPart}${fromPart}${toPart}${langPart}`;
  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  if (!res.ok) throw new Error(`Failed to fetch chats (8010): ${res.status}`);
  return await res.json();
}

export async function exportSessions({ adminEmail }: { adminEmail: string }): Promise<void> {
  const url = `${API_BASE_URL}/admin/export_sessions`;
  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  if (!res.ok) throw new Error(`Failed to export sessions: ${res.status}`);
  const blob = await res.blob();
  const urlObject = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = urlObject;
  a.download = 'sessions_export.xlsx';
  a.click();
  URL.revokeObjectURL(urlObject);
}

// Alternate export (admin service on port 8001)
export async function exportSessionsAdmin2({ adminEmail, user_id, lang, from_date, to_date, fileName }: { adminEmail: string; user_id?: string; lang?: string; from_date?: string; to_date?: string; fileName?: string }): Promise<void> {
  const userIdPart = user_id ? `user_id=${encodeURIComponent(user_id)}` : '';
  const langPart = lang && lang !== 'all' ? `lang=${encodeURIComponent(lang)}` : '';
  const fromPart = from_date ? `from_date=${encodeURIComponent(from_date)}` : '';
  const toPart = to_date ? `to_date=${encodeURIComponent(to_date)}` : '';

  const queryParams = [userIdPart, langPart, fromPart, toPart].filter(Boolean).join('&');
  const url = `${ADMIN_API2_BASE_URL}/admin/export_sessions${queryParams ? `?${queryParams}` : ''}`;

  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  if (!res.ok) throw new Error(`Failed to export sessions: ${res.status}`);
  const blob = await res.blob();
  const urlObject = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = urlObject;
  const disposition = res.headers.get('content-disposition') || '';
  const match = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(disposition || '');
  const resolvedName = fileName || decodeURIComponent(match?.[1] || match?.[2] || 'sessions_export.xlsx');
  a.download = resolvedName;
  a.click();
  URL.revokeObjectURL(urlObject);
}

// ---- Conversation messages (admin) ----
export interface Message {
  id: number;
  role: string;
  message_text: string;
  comments: string | null;
  is_failed: number;
  created_utc?: string;
  user_name?: string;
  rating?: number | null;
}

export interface GetAllMessagesResponse {
  page: number;
  page_size: number;
  total_pages: number;
  total_msgs: number;
  data: Message[];
}

export async function getAllMessages({ chat_id, page = 1, page_size = 10, adminEmail, status }: { chat_id: string; page?: number; page_size?: number; adminEmail: string; status?: 'success' | 'failed' }): Promise<GetAllMessagesResponse> {
  const statusPart = status ? `&status=${status}` : '';
  const url = `${API_BASE_URL}/admin/get_all_messages?chat_id=${encodeURIComponent(chat_id)}&page=${page}&page_size=${page_size}${statusPart}`;
  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  if (!res.ok) throw new Error(`Failed to fetch messages: ${res.status}`);
  return await res.json();
}

export async function exportMessages({ session_id, adminEmail, lang, fileName }: { session_id: string; adminEmail: string; lang?: string; fileName?: string }): Promise<void> {
  const langPart = lang ? `&lang=${encodeURIComponent(lang)}` : '';
  const url = `${ADMIN_API2_BASE_URL}/admin/export_messages?session_id=${encodeURIComponent(session_id)}${langPart}`;
  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  if (!res.ok) throw new Error(`Failed to export messages: ${res.status}`);
  const blob = await res.blob();
  const urlObject = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = urlObject;
  const disposition = res.headers.get('content-disposition') || '';
  const match = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(disposition || '');
  const resolvedName = fileName || decodeURIComponent(match?.[1] || match?.[2] || 'messages_export.xlsx');
  a.download = resolvedName;
  a.click();
  URL.revokeObjectURL(urlObject);
}

// Export failed sessions (sessions with failed messages)
export async function exportFailedSessions({ adminEmail, user_id, lang, from_date, to_date, fileName }: { adminEmail: string; user_id?: string; lang?: string; from_date?: string; to_date?: string; fileName?: string }): Promise<void> {
  const userIdPart = user_id ? `user_id=${encodeURIComponent(user_id)}` : '';
  const langPart = lang && lang !== 'all' ? `lang=${encodeURIComponent(lang)}` : '';
  const fromPart = from_date ? `from_date=${encodeURIComponent(from_date)}` : '';
  const toPart = to_date ? `to_date=${encodeURIComponent(to_date)}` : '';

  const queryParams = [userIdPart, langPart, fromPart, toPart].filter(Boolean).join('&');
  const url = `${ADMIN_API2_BASE_URL}/admin/export_failed_sessions${queryParams ? `?${queryParams}` : ''}`;

  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  if (!res.ok) throw new Error(`Failed to export failed sessions: ${res.status}`);
  const blob = await res.blob();
  const urlObject = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = urlObject;
  const disposition = res.headers.get('content-disposition') || '';
  const match = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(disposition || '');
  const resolvedName = fileName || decodeURIComponent(match?.[1] || match?.[2] || 'failed_sessions_export.xlsx');
  a.download = resolvedName;
  a.click();
  URL.revokeObjectURL(urlObject);
}

// Export all failed messages (across all sessions)
export async function exportFailedMessages({ adminEmail, user_id, lang, from_date, to_date, fileName }: { adminEmail: string; user_id?: string; lang?: string; from_date?: string; to_date?: string; fileName?: string }): Promise<void> {
  const userIdPart = user_id ? `user_id=${encodeURIComponent(user_id)}` : '';
  const langPart = lang && lang !== 'all' ? `lang=${encodeURIComponent(lang)}` : '';
  const fromPart = from_date ? `from_date=${encodeURIComponent(from_date)}` : '';
  const toPart = to_date ? `to_date=${encodeURIComponent(to_date)}` : '';

  const queryParams = [userIdPart, langPart, fromPart, toPart].filter(Boolean).join('&');
  const url = `${ADMIN_API2_BASE_URL}/admin/export_failed_messages${queryParams ? `?${queryParams}` : ''}`;

  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  if (!res.ok) throw new Error(`Failed to export failed messages: ${res.status}`);
  const blob = await res.blob();
  const urlObject = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = urlObject;
  const disposition = res.headers.get('content-disposition') || '';
  const match = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(disposition || '');
  const resolvedName = fileName || decodeURIComponent(match?.[1] || match?.[2] || 'failed_messages_export.xlsx');
  a.download = resolvedName;
  a.click();
  URL.revokeObjectURL(urlObject);
}

// Export failed messages for a specific session
export async function exportFailedMessagesBySession({ session_id, adminEmail, lang, fileName }: { session_id: string; adminEmail: string; lang?: string; fileName?: string }): Promise<void> {
  const langPart = lang ? `&lang=${encodeURIComponent(lang)}` : '';
  const url = `${ADMIN_API2_BASE_URL}/admin/export_failed_messages_by_session?session_id=${encodeURIComponent(session_id)}${langPart}`;
  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  if (!res.ok) throw new Error(`Failed to export failed messages by session: ${res.status}`);
  const blob = await res.blob();
  const urlObject = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = urlObject;
  const disposition = res.headers.get('content-disposition') || '';
  const match = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(disposition || '');
  const resolvedName = fileName || decodeURIComponent(match?.[1] || match?.[2] || 'failed_messages_export.xlsx');
  a.download = resolvedName;
  a.click();
  URL.revokeObjectURL(urlObject);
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

export async function updateMemberStatus({ id, is_active, adminEmail, language }: { id: string | number; is_active: number; adminEmail: string; language?: string }): Promise<MemberApi> {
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
  if (!res.ok) {
    const errorMessage = language === 'Japanese'
      ? `メンバーステータスの更新に失敗しました`
      : `Failed to update member status`;
    throw new Error(errorMessage);
  }
  const data = await res.json();
  return data.item || data;
}

export async function updateMemberRole({ id, role, adminEmail }: { id: string | number; role: string; adminEmail: string }): Promise<MemberApi> {
  const url = `${API_BASE_URL}/admin/members/${id}/role`;
  const res = await fetch(url, {
    method: 'PUT',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ role }),
  });
  if (!res.ok) throw new Error(`You cannot modify your own role.`);
  const data = await res.json();
  return data.item || data;
}

// Azure QnA Management APIs
export interface QnAPair {
  id: string;
  answer: string;
  source: string;
  questions: string[];
  metadata?: Record<string, any>;
  lastUpdated?: string;
}

export interface GetQnAsParams {
  language?: string;
  source?: string;
  top?: number;
  skip?: number;
  search?: string;
  adminEmail: string;
}

export interface GetQnAsResponse {
  value: QnAPair[];
  totalCount?: number;
  skip?: number;
  top?: number;
  hasMore?: boolean;
  nextLink?: string;
}

export async function getQnAs(params: GetQnAsParams & { cacheBust?: boolean }): Promise<GetQnAsResponse> {
  const { language = 'en', source, top = 100, skip = 0, search, adminEmail, cacheBust = false } = params;
  const sourceParam = source ? `&source=${encodeURIComponent(source)}` : '';
  const searchParam = search ? `&search=${encodeURIComponent(search)}` : '';
  // Add cache-busting timestamp to prevent stale data, especially on dev
  const cacheBustParam = cacheBust ? `&_t=${Date.now()}` : '';
  const url = `${API_BASE_URL}/admin/qna?language=${language}&top=${top}&skip=${skip}${sourceParam}${searchParam}${cacheBustParam}`;
  
  try {
    const res = await fetch(url, {
      method: 'GET',
      headers: {
        'accept': 'application/json',
        'x-admin-email': adminEmail,
        'Cache-Control': 'no-cache, no-store, must-revalidate',
        'Pragma': 'no-cache',
        'Expires': '0',
      },
    });
    
    if (!res.ok) {
      const error = await res.json().catch(() => ({ detail: `Failed to fetch QnAs: ${res.status}` }));
      const errorDetail = error.detail || error.message || `Failed to fetch QnAs: ${res.status}`;
      
      // Check if error message contains network-related keywords
      const errorLower = errorDetail.toLowerCase();
      if (errorLower.includes('connection') || 
          errorLower.includes('network') || 
          errorLower.includes('failed to resolve') ||
          errorLower.includes('getaddrinfo failed') ||
          errorLower.includes('name resolution') ||
          errorLower.includes('httpsconnectionpool') ||
          errorLower.includes('max retries exceeded')) {
        throw new Error('NETWORK_ERROR');
      }
      
      throw new Error(errorDetail);
    }
    
    return await res.json();
  } catch (err: any) {
    // Catch network errors from fetch itself (offline, DNS failure, etc.)
    if (err instanceof TypeError && (err.message.includes('fetch') || err.message.includes('network') || err.message.includes('Failed to fetch'))) {
      throw new Error('NETWORK_ERROR');
    }
    // Check if error message contains network-related keywords
    const errorMessage = err.message || err.toString() || '';
    const errorLower = errorMessage.toLowerCase();
    if (errorLower.includes('connection') || 
        errorLower.includes('network') || 
        errorLower.includes('failed to resolve') ||
        errorLower.includes('getaddrinfo failed') ||
        errorLower.includes('name resolution') ||
        errorLower.includes('httpsconnectionpool') ||
        errorLower.includes('max retries exceeded') ||
        errorMessage === 'NETWORK_ERROR') {
      throw new Error('NETWORK_ERROR');
    }
    // Re-throw other errors
    throw err;
  }
}

export interface UpdateQnAParams {
  qnaId: string;
  language?: string;
  questions?: string[];
  answer?: string;
  metadata?: Record<string, any>;
  adminEmail: string;
}

export async function updateQnA(params: UpdateQnAParams): Promise<{ ok: boolean }> {
  const { qnaId, language = 'en', questions, answer, metadata, adminEmail } = params;
  const url = `${API_BASE_URL}/admin/qna/${encodeURIComponent(qnaId)}?language=${language}`;
  
  const res = await fetch(url, {
    method: 'PATCH',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      questions,
      answer,
      metadata,
    }),
  });
  
  if (!res.ok) {
    let errorMessage = `Failed to update QnA: ${res.status}`;
    try {
      const error = await res.json();
      // Handle Azure QnA error format: { error: { code, message, details: [...] } }
      if (error.error) {
        const details = error.error.details || [];
        if (details.length > 0) {
          // Extract the first detail message
          errorMessage = details[0].message || error.error.message || errorMessage;
        } else {
          errorMessage = error.error.message || errorMessage;
        }
      } else if (error.detail) {
        errorMessage = error.detail;
      } else if (error.message) {
        errorMessage = error.message;
      }
    } catch (_) {
      // If JSON parsing fails, use default message
    }
    const error = new Error(errorMessage) as Error & { status?: number; details?: any };
    error.status = res.status;
    throw error;
  }
  
  return await res.json();
}

export interface AddQnAParams {
  language?: string;
  questions: string[];
  answer: string;
  source?: string;
  metadata?: Record<string, any>;
  adminEmail: string;
}

export async function addQnA(params: AddQnAParams): Promise<{ ok: boolean }> {
  const { language = 'en', questions, answer, source, metadata, adminEmail } = params;
  const url = `${API_BASE_URL}/admin/qna?language=${language}`;
  
  const res = await fetch(url, {
    method: 'POST',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      questions,
      answer,
      source,
      metadata,
    }),
  });
  
  if (!res.ok) {
    let errorMessage = `Failed to add QnA: ${res.status}`;
    try {
      const error = await res.json();
      // Handle Azure QnA error format: { error: { code, message, details: [...] } }
      if (error.error) {
        const details = error.error.details || [];
        if (details.length > 0) {
          // Extract the first detail message
          errorMessage = details[0].message || error.error.message || errorMessage;
        } else {
          errorMessage = error.error.message || errorMessage;
        }
      } else if (error.detail) {
        errorMessage = error.detail;
      } else if (error.message) {
        errorMessage = error.message;
      }
    } catch (_) {
      // If JSON parsing fails, use default message
    }
    const error = new Error(errorMessage) as Error & { status?: number; details?: any };
    error.status = res.status;
    throw error;
  }
  
  return await res.json();
}

export interface DeleteQnAParams {
  qnaId: string;
  language?: string;
  adminEmail: string;
}

export async function deleteQnA(params: DeleteQnAParams): Promise<{ ok: boolean }> {
  const { qnaId, language = 'en', adminEmail } = params;
  const url = `${API_BASE_URL}/admin/qna/${encodeURIComponent(qnaId)}?language=${language}`;
  
  const res = await fetch(url, {
    method: 'DELETE',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: `Failed to delete QnA: ${res.status}` }));
    throw new Error(error.detail || `Failed to delete QnA: ${res.status}`);
  }
  
  return await res.json();
}

export interface BulkUploadQnAParams {
  file: File;
  language?: string;
  adminEmail: string;
  onProgress?: (progress: number) => void;
}

export interface BulkUploadQnAResponse {
  status: 'success' | 'error' | 'partial';
  fileName: string;
  imported: boolean;
  deployed: boolean;
  deployment_warning?: string;
  errors: string[];
  uploaded?: number;
  updated?: number;
  added?: number;
  failed?: number;
  totalRows?: number;
  validRows?: number;
  batches?: number;
  uploadErrors?: string[];
  failedQnas?: any[];
  warnings?: string[];
  duplicatesSkipped?: number;
}

export interface BulkUploadJobResponse {
  jobId: string;
  status: string;
  message?: string;
}

export interface BulkUploadStatusResponse {
  jobId: string;
  status: 'pending' | 'parsing' | 'uploading_blob' | 'uploading_qnas' | 'deploying' | 'completed' | 'failed';
  progress: number;
  result?: BulkUploadQnAResponse;
  error?: string;
  createdAt: string;
  updatedAt: string;
  filename?: string;
  language?: string;
}

export interface ExportQnAParams {
  language?: string;
  adminEmail: string;
}

export async function exportQnA(params: ExportQnAParams): Promise<void> {
  const { language = 'en', adminEmail } = params;
  // Backend expects 'lang' parameter, convert 'en'/'ja' to match backend format
  const lang = language === 'ja' ? 'ja' : 'en';
  const url = `${API_BASE_URL}/admin/export_qna?lang=${lang}`;
  
  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      'x-admin-email': adminEmail,
    },
  });
  
  if (!res.ok) {
    throw new Error(`Failed to export QnA: ${res.status}`);
  }
  
  const blob = await res.blob();
  const urlObject = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = urlObject;
  
  // Extract filename from Content-Disposition header
  const disposition = res.headers.get('content-disposition') || '';
  const match = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(disposition || '');
  const defaultName = decodeURIComponent(match?.[1] || match?.[2] || `qna_export_${language}_${new Date().toISOString().split('T')[0]}.xlsx`);
  a.download = defaultName;
  a.click();
  URL.revokeObjectURL(urlObject);
}

export async function bulkUploadQnA(params: BulkUploadQnAParams): Promise<BulkUploadJobResponse> {
  const { file, language = 'en', adminEmail, onProgress } = params;
  const url = `${API_BASE_URL}/admin/qna/bulk-upload?language=${language}`;
  
  const formData = new FormData();
  formData.append('file', file);
  
  // Use XMLHttpRequest for progress tracking (file upload progress only)
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    
    // Track file upload progress (not processing progress)
    xhr.upload.addEventListener('progress', (e) => {
      if (e.lengthComputable && onProgress) {
        // File upload is typically fast, so we'll cap it at 10% of total progress
        const percentComplete = (e.loaded / e.total) * 10;
        onProgress(percentComplete);
      }
    });
    
    // Handle completion
    xhr.addEventListener('load', () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          const response = JSON.parse(xhr.responseText);
          resolve(response);
        } catch (e) {
          reject(new Error('Failed to parse response'));
        }
      } else {
        try {
          const error = JSON.parse(xhr.responseText);
          reject(new Error(error.detail || `Upload failed: ${xhr.status}`));
        } catch (e) {
          reject(new Error(`Upload failed: ${xhr.status}`));
        }
      }
    });
    
    // Handle errors
    xhr.addEventListener('error', () => {
      reject(new Error('Network error during upload'));
    });
    
    // Handle abort
    xhr.addEventListener('abort', () => {
      reject(new Error('Upload cancelled'));
    });
    
    // Start request
    xhr.open('POST', url);
    xhr.setRequestHeader('x-admin-email', adminEmail);
    xhr.send(formData);
  });
}

export async function getBulkUploadStatus(
  jobId: string,
  adminEmail: string
): Promise<BulkUploadStatusResponse> {
  const url = `${API_BASE_URL}/admin/qna/bulk-upload/${jobId}/status`;
  
  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: `Failed to get upload status: ${res.status}` }));
    throw new Error(error.detail || `Failed to get upload status: ${res.status}`);
  }
  
  return await res.json();
}

export interface SyncQnAParams {
  language?: string;
  adminEmail: string;
}

export interface SyncQnAResponse {
  ok: boolean;
  status: string;
  message: string;
  deployment_name: string;
  async: boolean;
}

export async function syncQnA(params: SyncQnAParams): Promise<SyncQnAResponse> {
  const { language = 'en', adminEmail } = params;
  const lang = language === 'ja' ? 'ja' : 'en';
  const url = `${API_BASE_URL}/admin/qna/sync?language=${lang}`;
  
  const res = await fetch(url, {
    method: 'POST',
    headers: {
      'accept': 'application/json',
      'x-admin-email': adminEmail,
    },
  });
  
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: `Failed to sync QnA: ${res.status}` }));
    throw new Error(error.detail || `Failed to sync QnA: ${res.status}`);
  }
  
  return await res.json();
}
