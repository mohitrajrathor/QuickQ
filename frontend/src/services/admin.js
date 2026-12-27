// Admin console API client. Codes against the shared Admin API contract
// (prefix /api/v1/admin, admin-only). Uses the shared axios instance, which
// already attaches the bearer token and handles refresh on 401.
import api from '@/services/api'

const BASE = '/admin'

// Drop empty filter values so the backend receives only meaningful params.
function clean(params = {}) {
  return Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined),
  )
}

export const adminApi = {
  // range: '24h' | '7d' | '30d'
  getKpis: (range = '24h') => api.get(`${BASE}/kpis`, { params: { range } }).then((r) => r.data),

  getSystem: () => api.get(`${BASE}/system`).then((r) => r.data),

  listUsers: ({ search, page = 1, pageSize = 20 } = {}) =>
    api
      .get(`${BASE}/users`, { params: clean({ search, page, page_size: pageSize }) })
      .then((r) => r.data),

  // patch: { is_active?: boolean, is_admin?: boolean }
  updateUser: (id, patch) => api.patch(`${BASE}/users/${id}`, patch).then((r) => r.data),

  listChatbots: ({ search, page = 1, pageSize = 20 } = {}) =>
    api
      .get(`${BASE}/chatbots`, { params: clean({ search, page, page_size: pageSize }) })
      .then((r) => r.data),

  updateChatbot: (id, patch) => api.patch(`${BASE}/chatbots/${id}`, patch).then((r) => r.data),

  getSettings: () => api.get(`${BASE}/settings`).then((r) => r.data),

  // Partial update: send only changed fields.
  updateSettings: (patch) => api.put(`${BASE}/settings`, patch).then((r) => r.data),

  listQueryLogs: ({ status, mode, page = 1, pageSize = 25 } = {}) =>
    api
      .get(`${BASE}/query-logs`, { params: clean({ status, mode, page, page_size: pageSize }) })
      .then((r) => r.data),

  listAuditLogs: ({ page = 1, pageSize = 25 } = {}) =>
    api
      .get(`${BASE}/audit-logs`, { params: clean({ page, page_size: pageSize }) })
      .then((r) => r.data),
}

// Turn an axios error into a single human-readable sentence (FastAPI detail
// may be a string or a list of pydantic validation errors).
export function adminErrorMessage(err, fallback = 'Something went wrong. Please try again.') {
  const status = err?.response?.status
  const detail = err?.response?.data?.detail
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((d) => {
        const field = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : ''
        return field ? `${field}: ${d.msg}` : d.msg
      })
      .join('; ')
  }
  if (typeof detail === 'string' && detail) return detail
  if (status === 403) return 'You need admin privileges to view this.'
  if (status === 429) return 'Too many requests. Please wait a moment and retry.'
  if (!err?.response) return 'Cannot reach the server. Check your connection and retry.'
  return fallback
}

export default adminApi
