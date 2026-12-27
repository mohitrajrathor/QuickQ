<script setup>
import ProgressBar from 'primevue/progressbar'
import { RAGAS_METRICS, avgKey, scoreTone } from './evalMetrics'
import { formatScore, formatDateTime } from '@/utils/format'

defineProps({
  run: { type: Object, default: null },
})
</script>

<template>
  <section aria-labelledby="scores-title">
    <div class="mb-3 flex items-end justify-between">
      <h2 id="scores-title" class="text-base font-semibold text-fg">Latest scores</h2>
      <p v-if="run" class="text-xs text-muted">Run from {{ formatDateTime(run.created_at) }} · {{ run.results?.length || 0 }} questions</p>
    </div>
    <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <div v-for="m in RAGAS_METRICS" :key="m.key" class="qq-card p-4">
        <p class="flex items-center gap-1.5 text-xs font-medium text-muted">
          {{ m.label }}
          <i class="pi pi-info-circle cursor-help text-[10px]" v-tooltip.top="m.help" tabindex="0" :aria-label="m.help" />
        </p>
        <p class="mt-1.5 text-2xl font-semibold tabular-nums tracking-tight" :class="scoreTone(run?.[avgKey(m.key)])">
          {{ formatScore(run?.[avgKey(m.key)]) }}
        </p>
        <ProgressBar :value="Math.round((run?.[avgKey(m.key)] ?? 0) * 100)" :show-value="false" class="mt-2 !h-1" :aria-label="`${m.label} score`" />
      </div>
    </div>
    <p v-if="!run" class="mt-3 text-xs text-muted">No completed evaluation yet. Scores range from 0 to 1; higher is better.</p>
  </section>
</template>
