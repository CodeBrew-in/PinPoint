/** Calls for the admin area (docs/api-contract.md, version 6). Only an admin account may use these; the server checks. */
import { downloadFile, request } from '../lib/http';

export interface DayCount { day: string; count: number }
export interface ServerDay { day: string; requests: number; errors_4xx: number; errors_5xx: number; average_ms: number }

export interface AdminStats {
  generated_at: string;
  users: { total: number; confirmed: number; new_7_days: number; new_30_days: number; suspended: number };
  maps: { total: number; public: number; private: number; hidden: number };
  content: { places: number; hidden_places: number; photos: number; notes: number; photo_bytes: number };
  reports: { open: number; resolved: number };
  signups_per_day: DayCount[];
  server: {
    today: ServerDay;
    last_30_days: { requests: number; server_errors: number; error_rate_percent: number; average_ms: number };
    per_day: ServerDay[];
  };
}

export type AdminRole = 'admin' | 'moderator' | 'member';

export interface AdminUser {
  id: number; email: string; username: string; name: string;
  role: AdminRole; stored_role: 'user' | 'moderator' | 'admin'; listed_in_settings: boolean;
  email_verified: boolean; suspended: boolean; suspended_reason: string | null;
  created_at: string; maps: number; places: number;
  photos?: number; reports_against_their_places?: number; reports_made?: number;
}

export interface AdminMap {
  id: number; title: string; category: string; visibility: 'public' | 'private';
  owner_id: number; owner_username: string; places: number; hidden: boolean; created_at: string; updated_at: string;
}

export interface AdminPlace {
  id: number; name: string; map_id: number | null; map_title: string | null; owner_id: number; owner_username: string;
  visibility: string; hidden: boolean; map_hidden: boolean; lat: number; lng: number; tags: string[]; photos: number; created_at: string;
}

export interface AdminReport {
  id: number; location_id: number | null; place_name: string; map_title: string | null; kind: string; note: string;
  reporter_username: string; status: 'open' | 'dismissed' | 'removed'; created_at: string;
}

export interface AuditRow {
  id: number; actor: string | null; action: string; target_type: string; target_id: number | null; detail: string; created_at: string;
}

export interface AdminSettings {
  banner_text: string; banner_level: 'info' | 'warning'; signups: 'open' | 'closed' | 'default';
  signups_open: boolean; signups_default_open: boolean;
}

export interface Page<T> { total: number; items: T[] }

const qs = (params: Record<string, string | number | boolean | undefined>) => {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') q.set(k, String(v));
  const text = q.toString();
  return text ? `?${text}` : '';
};

export const PAGE_SIZE = 25;

export const loadStats = () => request<AdminStats>('/admin/stats');

export const loadUsers = (p: { search?: string; role?: string; offset?: number }) =>
  request<Page<AdminUser>>(`/admin/users${qs({ search: p.search, role: p.role, limit: PAGE_SIZE, offset: p.offset ?? 0 })}`);
export const loadUser = (id: number) => request<AdminUser>(`/admin/users/${id}`);
export const suspendUser = (id: number, reason: string) => request<AdminUser>(`/admin/users/${id}/suspend`, { json: { reason } });
export const unsuspendUser = (id: number) => request<AdminUser>(`/admin/users/${id}/unsuspend`, { method: 'POST' });
export const confirmUserEmail = (id: number) => request<AdminUser>(`/admin/users/${id}/verify-email`, { method: 'POST' });
export const setUserRole = (id: number, role: 'user' | 'moderator' | 'admin') =>
  request<AdminUser>(`/admin/users/${id}/role`, { method: 'PUT', json: { role } });
export const deleteUser = (id: number) => request<void>(`/admin/users/${id}`, { method: 'DELETE' });

export const loadAdminMaps = (p: { search?: string; visibility?: string; hidden?: string; offset?: number }) =>
  request<Page<AdminMap>>(`/admin/maps${qs({ search: p.search, visibility: p.visibility, hidden: p.hidden, limit: PAGE_SIZE, offset: p.offset ?? 0 })}`);
export const hideMap = (id: number, reason: string) => request<AdminMap>(`/admin/maps/${id}/hide`, { json: { reason } });
export const unhideMap = (id: number) => request<AdminMap>(`/admin/maps/${id}/unhide`, { method: 'POST' });
export const removeMap = (id: number) => request<void>(`/admin/maps/${id}`, { method: 'DELETE' });

export const loadAdminPlaces = (p: { search?: string; hidden?: string; offset?: number }) =>
  request<Page<AdminPlace>>(`/admin/places${qs({ search: p.search, hidden: p.hidden, limit: PAGE_SIZE, offset: p.offset ?? 0 })}`);
export const hidePlace = (id: number, reason: string) => request<AdminPlace>(`/admin/places/${id}/hide`, { json: { reason } });
export const unhidePlace = (id: number) => request<AdminPlace>(`/admin/places/${id}/unhide`, { method: 'POST' });
export const removePlace = (id: number) => request<void>(`/admin/places/${id}`, { method: 'DELETE' });
export const bulkPlaces = (ids: number[], action: 'hide' | 'unhide' | 'delete') =>
  request<{ done: number; skipped: number }>('/admin/places/bulk', { json: { ids, action } });

export const loadAdminReports = (p: { status?: string; offset?: number }) =>
  request<Page<AdminReport>>(`/admin/reports${qs({ status: p.status ?? 'all', limit: PAGE_SIZE, offset: p.offset ?? 0 })}`);
export const bulkReports = (ids: number[], action: 'dismiss' | 'remove') =>
  request<{ done: number; skipped: number }>('/admin/reports/bulk', { json: { ids, action } });

export const loadAudit = (p: { action?: string; offset?: number }) =>
  request<Page<AuditRow>>(`/admin/audit${qs({ action: p.action, limit: PAGE_SIZE, offset: p.offset ?? 0 })}`);

export const loadSettings = () => request<AdminSettings>('/admin/settings');
export const saveSettings = (body: { banner_text?: string; banner_level?: 'info' | 'warning'; signups?: 'open' | 'closed' | 'default' }) =>
  request<AdminSettings>('/admin/settings', { method: 'PUT', json: body });

export const exportCsv = (kind: 'users' | 'places' | 'reports' | 'audit') =>
  downloadFile(`/admin/export/${kind}.csv`, `pinpoint-${kind}.csv`);
