<script setup>
import { computed } from 'vue'

const props = defineProps({
  status: { type: String, default: '' },
})

const MAP = {
  ready: { label: 'Ready', cls: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20 dark:bg-emerald-500/10 dark:text-emerald-300', dot: 'bg-emerald-500' },
  complete: { label: 'Complete', cls: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20 dark:bg-emerald-500/10 dark:text-emerald-300', dot: 'bg-emerald-500' },
  completed: { label: 'Complete', cls: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20 dark:bg-emerald-500/10 dark:text-emerald-300', dot: 'bg-emerald-500' },
  active: { label: 'Active', cls: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20 dark:bg-emerald-500/10 dark:text-emerald-300', dot: 'bg-emerald-500' },
  pending: { label: 'Queued', cls: 'bg-slate-100 text-slate-700 ring-slate-500/20 dark:bg-slate-500/10 dark:text-slate-300', dot: 'bg-slate-400', pulse: true },
  processing: { label: 'Processing', cls: 'bg-amber-50 text-amber-800 ring-amber-600/20 dark:bg-amber-500/10 dark:text-amber-300', dot: 'bg-amber-500', pulse: true },
  running: { label: 'Running', cls: 'bg-amber-50 text-amber-800 ring-amber-600/20 dark:bg-amber-500/10 dark:text-amber-300', dot: 'bg-amber-500', pulse: true },
  failed: { label: 'Failed', cls: 'bg-red-50 text-red-700 ring-red-600/20 dark:bg-red-500/10 dark:text-red-300', dot: 'bg-red-500' },
  inactive: { label: 'Inactive', cls: 'bg-slate-100 text-slate-600 ring-slate-500/20 dark:bg-slate-500/10 dark:text-slate-400', dot: 'bg-slate-400' },
  revoked: { label: 'Revoked', cls: 'bg-slate-100 text-slate-600 ring-slate-500/20 dark:bg-slate-500/10 dark:text-slate-400', dot: 'bg-slate-400' },
  public: { label: 'Public', cls: 'bg-indigo-50 text-indigo-700 ring-indigo-600/20 dark:bg-indigo-500/10 dark:text-indigo-300', dot: 'bg-indigo-500' },
  restricted: { label: 'Restricted', cls: 'bg-violet-50 text-violet-700 ring-violet-600/20 dark:bg-violet-500/10 dark:text-violet-300', dot: 'bg-violet-500' },
}

const conf = computed(
  () => MAP[props.status?.toLowerCase()] || { label: props.status || 'Unknown', cls: MAP.inactive.cls, dot: 'bg-slate-400' },
)
</script>

<template>
  <span
    class="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset"
    :class="conf.cls"
  >
    <span class="h-1.5 w-1.5 rounded-full" :class="[conf.dot, conf.pulse ? 'animate-pulse' : '']" aria-hidden="true" />
    {{ conf.label }}
  </span>
</template>
