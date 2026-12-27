const ACCESS = 'access_token'
const REFRESH = 'refresh_token'

function read(key) {
  try {
    return localStorage.getItem(key) || ''
  } catch {
    return ''
  }
}

export const tokens = {
  get access() {
    return read(ACCESS)
  },
  get refresh() {
    return read(REFRESH)
  },
  set({ access_token, refresh_token }) {
    if (access_token) localStorage.setItem(ACCESS, access_token)
    if (refresh_token) localStorage.setItem(REFRESH, refresh_token)
  },
  clear() {
    localStorage.removeItem(ACCESS)
    localStorage.removeItem(REFRESH)
  },
}
