import { ref, computed } from 'vue'
import { useAuthStore } from '@/stores/auth'

const PREFIX = 'qq-onboarding'
const states = new Map() // storage key -> ref(flags)

function stateFor(key) {
  if (!states.has(key)) {
    let flags = {}
    try {
      flags = JSON.parse(localStorage.getItem(key) || '{}')
    } catch {
      flags = {}
    }
    states.set(key, ref(flags))
  }
  return states.get(key)
}

/** Persisted onboarding flags for steps the API can't cheaply tell us about, kept per user. */
export function useOnboarding() {
  const auth = useAuthStore()
  const key = computed(() => `${PREFIX}:${auth.user?.id || 'anonymous'}`)
  const flags = computed(() => stateFor(key.value).value)

  function mark(step) {
    const state = stateFor(key.value)
    if (state.value[step]) return
    state.value = { ...state.value, [step]: true }
    localStorage.setItem(key.value, JSON.stringify(state.value))
  }
  return { flags, mark }
}
