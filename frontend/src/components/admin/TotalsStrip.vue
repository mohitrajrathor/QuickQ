<script setup>
import { computed } from 'vue'
import Skeleton from 'primevue/skeleton'
import { formatCompact } from './format'

const props = defineProps({
  totals: { type: Object, default: null },
  loading: { type: Boolean, default: false },
})

const ITEMS = [
  { key: 'users', label: 'Users' },
  { key: 'active_users', label: 'Active users' },
  { key: 'chatbots', label: 'Chatbots' },
  { key: 'documents', label: 'Documents' },
  { key: 'chunks', label: 'Indexed chunks' },
  { key: 'queries', label: 'Queries (all time)' },
]
const rows = computed(() => ITEMS.map((i) => ({ ...i, value: formatCompact(props.totals?.[i.key]) })))
</script>

<template>
  <dl
    class="grid grid-cols-2 divide-line rounded-lg border border-line bg-surface sm:grid-cols-3 lg:grid-cols-6 lg:divide-x"
    aria-label="Platform totals"
  >
    <div v-for="row in rows" :key="row.key" class="px-4 py-3">
      <dt class="text-xs text-muted">{{ row.label }}</dt>
      <dd class="mt-0.5 text-base font-semibold tabular-nums text-fg">
        <Skeleton v-if="loading" width="3rem" height="1.25rem" />
        <template v-else>{{ row.value }}</template>
      </dd>
    </div>
  </dl>
</template>
