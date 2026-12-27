import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

/** Sign out (revoking the refresh token server-side) and land on the login page. */
export function useSignOut() {
  const router = useRouter()
  const auth = useAuthStore()

  return async function signOut() {
    auth.logout()
    const failure = await router.replace({ name: 'login' })
    // If the navigation was aborted or redirected, force a clean load of the login page.
    if (failure || router.currentRoute.value.name !== 'login') window.location.assign('/login')
  }
}
