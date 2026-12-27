import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { authService } from '@/services/auth'
import { tokens } from '@/services/tokens'
import { getErrorMessage } from '@/utils/errors'

function authErrorMessage(err, action) {
  const status = err?.response?.status
  if (status === 401) return 'Incorrect email or password.'
  if (status === 403 && action === 'register') {
    return 'New sign-ups are currently disabled by the administrator.'
  }
  if (status === 403) return getErrorMessage(err, 'This account has been deactivated.')
  if (status === 503) return 'QuickQ is in maintenance mode right now. Please try again in a little while.'
  if (status === 400 && action === 'register') {
    return getErrorMessage(err, 'We could not create your account.')
  }
  return getErrorMessage(err, action === 'register' ? 'Registration failed.' : 'Sign-in failed.')
}

export const useAuthStore = defineStore('auth', () => {
  const user = ref(null)
  const accessToken = ref(tokens.access)
  const loading = ref(false)
  const error = ref('')

  const isAuthenticated = computed(() => !!accessToken.value)
  const isAdmin = computed(() => !!user.value?.is_admin)
  const initials = computed(() => (user.value?.email || '?').slice(0, 2).toUpperCase())

  function syncTokens() {
    accessToken.value = tokens.access
    if (!accessToken.value) user.value = null
  }

  if (typeof window !== 'undefined') {
    window.addEventListener('qq:tokens-refreshed', syncTokens)
    window.addEventListener('qq:session-expired', syncTokens)
    // Keep multiple tabs in sync (sign out everywhere).
    window.addEventListener('storage', (e) => {
      if (e.key === 'access_token') syncTokens()
    })
  }

  async function authenticate(action, email, password) {
    loading.value = true
    error.value = ''
    try {
      const data =
        action === 'register'
          ? await authService.register(email.trim().toLowerCase(), password)
          : await authService.login(email.trim().toLowerCase(), password)
      tokens.set(data)
      accessToken.value = data.access_token
      await fetchMe()
      return true
    } catch (err) {
      error.value = authErrorMessage(err, action)
      return false
    } finally {
      loading.value = false
    }
  }

  const login = (email, password) => authenticate('login', email, password)
  const register = (email, password) => authenticate('register', email, password)

  async function fetchMe() {
    if (!accessToken.value) return null
    try {
      user.value = await authService.me()
      return user.value
    } catch (err) {
      if (err?.response?.status === 401) logout()
      user.value = null
      return null
    }
  }

  function clearError() {
    error.value = ''
  }

  function logout() {
    const refreshToken = tokens.refresh
    user.value = null
    accessToken.value = ''
    tokens.clear()
    // Revoke the refresh token server-side; the local session is already gone either way.
    if (refreshToken) authService.logout(refreshToken).catch(() => {})
  }

  return {
    user,
    accessToken,
    loading,
    error,
    isAuthenticated,
    isAdmin,
    initials,
    login,
    register,
    fetchMe,
    clearError,
    logout,
  }
})
