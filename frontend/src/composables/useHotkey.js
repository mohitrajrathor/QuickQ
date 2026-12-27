import { onMounted, onBeforeUnmount } from 'vue'

function isTyping(el) {
  if (!el) return false
  const tag = el.tagName
  return el.isContentEditable || tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT'
}

/** Register a single-key shortcut that is ignored while the user is typing. */
export function useHotkey(key, handler) {
  const onKey = (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey || isTyping(document.activeElement)) return
    if (e.key.toLowerCase() === key.toLowerCase()) {
      e.preventDefault()
      handler(e)
    }
  }
  onMounted(() => window.addEventListener('keydown', onKey))
  onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
}
