<script setup>
// Share-of-total breakdown rendered as labelled bars (value + percent in text).
import { computed } from 'vue'
import ProgressBar from 'primevue/progressbar'
import Skeleton from 'primevue/skeleton'
import AdminCard from './AdminCard.vue'
import { formatNumber } from './format'

const props = defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  // items: [{ key, label, value, icon? }]
  items: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
})

const total = computed(() => props.items.reduce((sum, i) => sum + (i.value || 0), 0))
const rows = computed(() =>
  props.items.map((i) => ({
    ...i,
    pct: total.value ? Math.round(((i.value || 0) / total.value) * 100) : 0,
  })),
)
</script>

<template>
  <AdminCard :title="title" :subtitle="subtitle">
    <div v-if="loading" class="space-y-4">
      <Skeleton v-for="n in 2" :key="n" height="2.25rem" />
    </div>
    <p v-else-if="!total" class="py-4 text-center text-sm text-muted">No queries in this window.</p>
    <ul v-else class="space-y-4">
      <li v-for="row in rows" :key="row.key">
        <div class="mb-1.5 flex items-center justify-between text-sm">
          <span class="flex items-center gap-2 text-fg-2">
            <i v-if="row.icon" :class="[row.icon, 'text-xs text-muted']" aria-hidden="true" />
            {{ row.label }}
          </span>
          <span class="tabular-nums text-fg">
            {{ formatNumber(row.value) }}
            <span class="ml-1 text-xs text-muted">{{ row.pct }}%</span>
          </span>
        </div>
        <ProgressBar
          :value="row.pct"
          :show-value="false"
          class="h-1.5!"
          :aria-label="`${row.label}: ${row.pct}% of queries`"
        />
      </li>
    </ul>
  </AdminCard>
</template>
