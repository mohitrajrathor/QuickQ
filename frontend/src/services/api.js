import axios from 'axios'
import { API_BASE_URL } from './config'
import { tokens } from './tokens'

export { API_BASE_URL }

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60_000,
  headers: { 'Content-Type': 'application/json' },
})

const AUTH_PATHS = ['/auth/login', '/auth/register', '/auth/refresh', '/auth/logout']

api.interceptors.request.use((config) => {
  const token = tokens.access
  if (token && !config.headers.Authorization) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

let refreshPromise = null

/**
 * Exchange the refresh token for a new access token.
 * Shared by axios and fetch-based (SSE) callers; concurrent calls share one request.
 * Resolves to the new access token or throws.
 */
export function refreshAccessToken() {
  if (refreshPromise) return refreshPromise
  const refreshToken = tokens.refresh
  if (!refreshToken) return Promise.reject(new Error('No refresh token'))

  refreshPromise = (async () => {
    let res
    try {
      res = await axios.post(`${API_BASE_URL}/auth/refresh`, { refresh_token: refreshToken })
    } catch (err) {
      // Older backend versions read the token from the query string.
      if (err.response?.status !== 422) throw err
      res = await axios.post(`${API_BASE_URL}/auth/refresh`, null, {
        params: { refresh_token: refreshToken },
      })
    }
    tokens.set(res.data)
    window.dispatchEvent(new CustomEvent('qq:tokens-refreshed'))
    return res.data.access_token
  })().finally(() => {
    refreshPromise = null
  })
  return refreshPromise
}

function sessionExpired() {
  tokens.clear()
  window.dispatchEvent(new CustomEvent('qq:session-expired'))
  const here = window.location.pathname + window.location.search
  if (!window.location.pathname.startsWith('/login')) {
    window.location.assign(`/login?expired=1&redirect=${encodeURIComponent(here)}`)
  }
}

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config
    const status = error.response?.status
    const isAuthCall = AUTH_PATHS.some((p) => original?.url?.includes(p))

    if (status === 401 && original && !original._retry && !isAuthCall && tokens.access) {
      original._retry = true
      try {
        const newToken = await refreshAccessToken()
        original.headers.Authorization = `Bearer ${newToken}`
        return api(original)
      } catch {
        sessionExpired()
      }
    }
    return Promise.reject(error)
  },
)

export default api
