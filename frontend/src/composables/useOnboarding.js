import { ref } from 'vue'

const KEY = 'qq-onboarding'
const state = ref(load())

function load() {
  try {
    return JSON.parse(localStorage.getItem(KEY) || '{}')
  } catch {
    return {}
  }
}

/** Persisted onboarding flags for steps the API can't cheaply tell us about. */
export function useOnboarding() {
  function mark(step) {
    if (state.value[step]) return
    state.value = { ...state.value, [step]: true }
    localStorage.setItem(KEY, JSON.stringify(state.value))
  }
  return { flags: state, mark }
}
