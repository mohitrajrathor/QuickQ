<script setup>
// Renders an audit-log `details` payload: compact summary inline, full JSON on expand.
import { computed } from 'vue'

const props = defineProps({
  details: { type: [Object, String, Array, null], default: null },
  full: { type: Boolean, default: false },
})

// Changes are stored as {field: [old, new]} (or {field: {old, new}}); show them as "old → new".
function describe(v) {
  if (Array.isArray(v) && v.length === 2) return `${JSON.stringify(v[0])} → ${JSON.stringify(v[1])}`
  if (v && typeof v === 'object' && 'old' in v && 'new' in v) return `${JSON.stringify(v.old)} → ${JSON.stringify(v.new)}`
  return typeof v === 'object' && v !== null ? JSON.stringify(v) : v
}

const summary = computed(() => {
  const d = props.details
  if (d === null || d === undefined || d === '') return '—'
  if (typeof d === 'string') return d
  if (Array.isArray(d)) return `${d.length} item(s)`
  const entries = Object.entries(d)
  if (!entries.length) return '—'
  return entries
    .slice(0, 3)
    .map(([k, v]) => `${k}: ${describe(v)}`)
    .join(' · ') + (entries.length > 3 ? ` · +${entries.length - 3} more` : '')
})
const pretty = computed(() =>
  typeof props.details === 'string' ? props.details : JSON.stringify(props.details, null, 2),
)
</script>

<template>
  <pre
    v-if="full"
    class="max-h-72 overflow-auto rounded-md bg-slate-900 p-3 font-mono text-xs leading-relaxed text-slate-100"
  >{{ pretty }}</pre>
  <span v-else class="block max-w-md truncate font-mono text-xs text-fg-2" :title="summary">{{ summary }}</span>
</template>
