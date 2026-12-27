// Polls `fn` every `intervalMs` while the tab is visible; exposes a ticking
// "last updated" label. Cleans up on unmount.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { formatRelative } from './format'

export function useAutoRefresh(fn, intervalMs = 30000) {
  const lastUpdated = ref(null)
  const now = ref(Date.now())
  const enabled = ref(true)
  let poll = null
  let tick = null

  async function run(opts) {
    await fn(opts)
    lastUpdated.value = Date.now()
  }

  function onVisibility() {
    if (document.visibilityState === 'visible' && enabled.value) {
      if (lastUpdated.value && Date.now() - lastUpdated.value > intervalMs) run({ silent: true })
    }
  }

  onMounted(() => {
    poll = setInterval(() => {
      if (enabled.value && document.visibilityState === 'visible') run({ silent: true })
    }, intervalMs)
    tick = setInterval(() => { now.value = Date.now() }, 5000)
    document.addEventListener('visibilitychange', onVisibility)
  })

  onBeforeUnmount(() => {
    clearInterval(poll)
    clearInterval(tick)
    document.removeEventListener('visibilitychange', onVisibility)
  })

  const lastUpdatedLabel = computed(() => formatRelative(lastUpdated.value, now.value))

  return { run, enabled, lastUpdated, lastUpdatedLabel }
}
