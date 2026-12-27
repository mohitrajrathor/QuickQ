<script setup>
import { computed } from 'vue'
import KpiTile from './KpiTile.vue'
import {
  formatCompact, formatLatency, formatNumber, formatPercent, formatUsd,
} from './format'

const props = defineProps({
  window: { type: Object, default: null },
  loading: { type: Boolean, default: false },
})

// Tone thresholds are presentation hints only.
function rateTone(v, warn, bad) {
  if (typeof v !== 'number') return ['neutral', '']
  if (v >= bad) return ['bad', 'High']
  if (v >= warn) return ['warn', 'Elevated']
  return ['good', 'Healthy']
}
function latencyTone(ms) {
  if (typeof ms !== 'number' || !ms) return ['neutral', '']
  if (ms >= 8000) return ['bad', 'Slow']
  if (ms >= 4000) return ['warn', 'Elevated']
  return ['good', 'Fast']
}

const tiles = computed(() => {
  const w = props.window || {}
  const [errTone, errLabel] = rateTone(w.error_rate, 0.02, 0.05)
  const [fbTone, fbLabel] = rateTone(w.fallback_rate, 0.1, 0.3)
  const [latTone, latLabel] = latencyTone(w.p95_latency_ms)
  const tokens = (w.prompt_tokens || 0) + (w.completion_tokens || 0)
  return [
    { label: 'Queries', icon: 'pi pi-comments', value: formatNumber(w.queries), caption: `${formatNumber(w.rate_limited)} rate-limited` },
    { label: 'Unique users', icon: 'pi pi-users', value: formatNumber(w.unique_users), caption: 'Signed-in users who queried' },
    { label: 'p95 latency', icon: 'pi pi-stopwatch', value: formatLatency(w.p95_latency_ms), caption: `p50 ${formatLatency(w.p50_latency_ms)} · avg ${formatLatency(w.avg_latency_ms)}`, tone: latTone, toneLabel: latLabel },
    { label: 'Error rate', icon: 'pi pi-exclamation-triangle', value: formatPercent(w.error_rate), caption: 'Failed RAG queries', tone: errTone, toneLabel: errLabel },
    { label: 'Guardrail blocks', icon: 'pi pi-shield', value: formatNumber(w.guardrail_blocks), caption: 'Toxicity + prompt injection' },
    { label: 'Fallback rate', icon: 'pi pi-sync', value: formatPercent(w.fallback_rate), caption: 'Answered by fallback model', tone: fbTone, toneLabel: fbLabel },
    { label: 'Est. LLM cost', icon: 'pi pi-dollar', value: formatUsd(w.est_cost_usd), caption: 'Estimated from token usage', hint: 'Estimate based on published per-token pricing' },
    { label: 'Tokens', icon: 'pi pi-database', value: formatCompact(tokens), caption: `${formatCompact(w.prompt_tokens)} in · ${formatCompact(w.completion_tokens)} out` },
  ]
})
</script>

<template>
  <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
    <KpiTile v-for="t in tiles" :key="t.label" v-bind="t" :loading="loading" />
  </div>
</template>
