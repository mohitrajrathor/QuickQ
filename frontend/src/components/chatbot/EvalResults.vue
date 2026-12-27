<script setup>
import { ref } from 'vue'
import { RAGAS_METRICS, scoreTone } from './evalMetrics'
import { formatScore } from '@/utils/format'

defineProps({
  run: { type: Object, required: true },
})
const open = ref(null)
</script>

<template>
  <section aria-labelledby="results-title">
    <h3 id="results-title" class="mb-3 text-sm font-semibold text-fg">Per-question results ({{ run.results.length }})</h3>
    <ul class="qq-card divide-y divide-line">
      <li v-for="r in run.results" :key="r.id">
        <button
          type="button"
          class="flex w-full items-center gap-4 px-4 py-3 text-left hover:bg-subtle/60"
          :aria-expanded="open === r.id"
          @click="open = open === r.id ? null : r.id"
        >
          <i :class="open === r.id ? 'pi pi-chevron-down' : 'pi pi-chevron-right'" class="text-[10px] text-muted" aria-hidden="true" />
          <span class="min-w-0 flex-1 truncate text-sm text-fg">{{ r.question }}</span>
          <span class="hidden gap-3 font-mono text-xs tabular-nums md:flex">
            <span v-for="m in RAGAS_METRICS" :key="m.key" :class="scoreTone(r[m.key])" :title="m.label">{{ formatScore(r[m.key]) }}</span>
          </span>
        </button>
        <div v-if="open === r.id" class="grid gap-4 bg-subtle/40 px-4 pb-4 pt-1 text-sm md:grid-cols-2">
          <div>
            <p class="mb-1 text-xs font-medium text-muted">Expected answer</p>
            <p class="whitespace-pre-wrap text-fg-2">{{ r.ground_truth }}</p>
          </div>
          <div>
            <p class="mb-1 text-xs font-medium text-muted">QuickQ answer</p>
            <p class="whitespace-pre-wrap text-fg-2">{{ r.generated_answer || '—' }}</p>
          </div>
          <dl class="grid grid-cols-2 gap-2 md:col-span-2 md:hidden">
            <div v-for="m in RAGAS_METRICS" :key="m.key" class="text-xs"><dt class="text-muted">{{ m.label }}</dt><dd class="font-mono" :class="scoreTone(r[m.key])">{{ formatScore(r[m.key]) }}</dd></div>
          </dl>
        </div>
      </li>
    </ul>
  </section>
</template>
