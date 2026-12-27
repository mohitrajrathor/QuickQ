import { ref, watch } from 'vue'

const STORAGE_KEY = 'qq-theme'
const preference = ref(readPreference())
const isDark = ref(false)
let media = null
let initialized = false

function readPreference() {
  try {
    return localStorage.getItem(STORAGE_KEY) || 'system'
  } catch {
    return 'system'
  }
}

function apply() {
  const systemDark = media ? media.matches : false
  isDark.value = preference.value === 'dark' || (preference.value === 'system' && systemDark)
  document.documentElement.classList.toggle('dark', isDark.value)
}

/** Theme preference: 'light' | 'dark' | 'system' (persisted in localStorage). */
export function useTheme() {
  if (!initialized && typeof window !== 'undefined') {
    initialized = true
    media = window.matchMedia('(prefers-color-scheme: dark)')
    media.addEventListener('change', apply)
    watch(preference, (value) => {
      try {
        localStorage.setItem(STORAGE_KEY, value)
      } catch {
        /* storage unavailable */
      }
      apply()
    })
    apply()
  }

  function setTheme(value) {
    preference.value = value
  }

  function toggle() {
    preference.value = isDark.value ? 'light' : 'dark'
  }

  return { preference, isDark, setTheme, toggle }
}
