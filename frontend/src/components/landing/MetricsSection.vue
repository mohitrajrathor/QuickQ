<script setup>
import { computed } from 'vue'
import SectionHeading from './SectionHeading.vue'
import metrics from '@/data/metrics.json'
import { formatDate } from '@/utils/format'

function display(m) {
  if (m.value == null) return '—'
  switch (m.format) {
    case 'score':
      return Number(m.value).toFixed(2)
    case 'ms':
      return m.value >= 1000 ? `${(m.value / 1000).toFixed(1)}s` : `${Math.round(m.value)}ms`
    case 'percent':
      return `${Math.round(Number(m.value) * (m.value <= 1 ? 100 : 1))}%`
    default:
      return String(m.value)
  }
}

const measured = computed(() => (metrics.measured_on ? `Measured on ${formatDate(metrics.measured_on)}` : 'Pending first benchmark run'))
const hasAny = computed(() => metrics.groups.some((g) => g.metrics.some((m) => m.value != null)))
</script>

<template>
  <section id="metrics" class="scroll-mt-16 border-t border-line bg-surface py-20">
    <div class="mx-auto max-w-6xl px-4 sm:px-6">
      <SectionHeading eyebrow="Measured, not claimed" title="Quality and performance numbers" description="Every number here comes from a reproducible run in the repository. Nothing is estimated." />
      <div class="grid gap-6 lg:grid-cols-2">
        <div v-for="g in metrics.groups" :key="g.id" class="qq-card p-6">
          <h3 class="text-sm font-semibold text-fg">{{ g.title }}</h3>
          <p class="mt-1 text-xs text-muted">{{ g.description }}</p>
          <dl class="mt-5 grid grid-cols-2 gap-4">
            <div v-for="m in g.metrics" :key="m.id" class="rounded-md border border-line bg-subtle p-4">
              <dt class="text-xs text-muted">{{ m.label }}</dt>
              <dd class="mt-1 text-2xl font-semibold tabular-nums tracking-tight" :class="m.value == null ? 'text-muted' : 'text-fg'">
                {{ display(m) }}
              </dd>
            </div>
          </dl>
        </div>
      </div>
      <p class="mt-6 text-center text-xs text-muted">
        {{ measured }}<template v-if="metrics.dataset"> · Dataset: {{ metrics.dataset }}</template>
        <template v-if="!hasAny"> · Values appear after the evaluation pipeline publishes results.</template>
      </p>
    </div>
  </section>
</template>
