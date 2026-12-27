// Backend location. VITE_API_URL may be the origin (https://api.example.com)
// or already include the /api/v1 prefix; both are accepted.
const RAW_API_URL = (
  import.meta.env.VITE_API_URL ||
  import.meta.env.VITE_API_BASE_URL ||
  'http://localhost:8000'
).trim()

export const API_ORIGIN = RAW_API_URL.replace(/\/+$/, '').replace(/\/api\/v1$/, '')
export const API_BASE_URL = `${API_ORIGIN}/api/v1`
export const API_DOCS_URL = `${API_ORIGIN}/docs`
export const DEMO_CHATBOT_ID = (import.meta.env.VITE_DEMO_CHATBOT_ID || '').trim()
export const GITHUB_URL = 'https://github.com/mohitrajrathor/QuickQ'
