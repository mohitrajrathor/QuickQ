<script setup>
import { computed } from 'vue'
import Skeleton from 'primevue/skeleton'
import AdminCard from './AdminCard.vue'

const props = defineProps({
  system: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  error: { type: String, default: '' },
})

const SERVICES = [
  { key: 'db', label: 'Database', icon: 'pi pi-database' },
  { key: 'redis', label: 'Redis', icon: 'pi pi-bolt' },
  { key: 'worker', label: 'Worker', icon: 'pi pi-cog' },
  { key: 'llm', label: 'LLM (Groq)', icon: 'pi pi-sparkles' },
  { key: 'nim', label: 'LLM backup (NVIDIA NIM)', icon: 'pi pi-clock' },
]
const STATES = {
  ok: { text: 'Operational', cls: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-400', icon: 'pi pi-check-circle' },
  error: { text: 'Down', cls: 'bg-red-50 text-red-700 dark:bg-red-500/10 dark:text-red-400', icon: 'pi pi-times-circle' },
  unconfigured: { text: 'Not configured', cls: 'bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-400', icon: 'pi pi-exclamation-circle' },
  unknown: { text: 'Unknown', cls: 'bg-subtle text-fg-2', icon: 'pi pi-question-circle' },
}

const rows = computed(() =>
  SERVICES.map((s) => ({ ...s, state: STATES[props.system?.[s.key]] || STATES.unknown })),
)
const allOk = computed(() => !!props.system && SERVICES.every((s) => props.system[s.key] === 'ok'))
</script>

<template>
  <AdminCard title="System health" :subtitle="allOk ? 'All systems operational' : 'Live dependency status'">
    <div v-if="loading" class="space-y-3">
      <Skeleton v-for="n in 5" :key="n" height="1.75rem" />
    </div>
    <p v-else-if="error" role="alert" class="flex items-center gap-2 text-sm text-red-700 dark:text-red-400">
      <i class="pi pi-times-circle" aria-hidden="true" /> {{ error }}
    </p>
    <template v-else>
      <ul class="space-y-2.5" aria-live="polite">
        <li v-for="row in rows" :key="row.key" class="flex items-center justify-between gap-3">
          <span class="flex items-center gap-2 text-sm text-fg-2">
            <i :class="[row.icon, 'text-xs text-muted']" aria-hidden="true" />{{ row.label }}
          </span>
          <span :class="['inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-medium', row.state.cls]">
            <i :class="[row.state.icon, 'text-[0.7rem]']" aria-hidden="true" />{{ row.state.text }}
          </span>
        </li>
      </ul>
      <dl class="mt-4 flex gap-6 border-t border-line pt-3 text-xs">
        <div><dt class="text-muted">Version</dt><dd class="font-mono text-fg">{{ system?.version || '—' }}</dd></div>
        <div><dt class="text-muted">Environment</dt><dd class="text-fg">{{ system?.environment || '—' }}</dd></div>
      </dl>
    </template>
  </AdminCard>
</template>
