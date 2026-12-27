<script setup>
// Line chart (PrimeVue Chart / chart.js) with a keyboard-accessible table view.
// series: [{ key, label, color: { light, dark }, data: number[] }]; one shared y-axis only.
import { computed, ref } from 'vue'
import Chart from 'primevue/chart'
import SelectButton from 'primevue/selectbutton'
import Skeleton from 'primevue/skeleton'
import AdminCard from './AdminCard.vue'
import AdminEmptyState from './AdminEmptyState.vue'
import { useTheme } from '@/composables/useTheme'

const props = defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  labels: { type: Array, default: () => [] },
  series: { type: Array, default: () => [] },
  format: { type: Function, default: (v) => String(v ?? '—') },
  loading: { type: Boolean, default: false },
  /** The last bucket is the current, still-filling period: draw it dashed so a dip doesn't read as an outage. */
  partialLast: { type: Boolean, default: true },
})

const { isDark } = useTheme()
const ink = computed(() => isDark.value
  ? { grid: '#1E293B', axis: '#334155', tick: '#94A3B8', legend: '#CBD5E1', tipBg: '#F1F5F9', tipFg: '#0F172A', ring: '#0B1222' }
  : { grid: '#F1F5F9', axis: '#E2E8F0', tick: '#64748B', legend: '#334155', tipBg: '#0F172A', tipFg: '#F8FAFC', ring: '#FFFFFF' })
const colorOf = (s) => (typeof s.color === 'string' ? s.color : isDark.value ? s.color.dark : s.color.light)

const view = ref('chart')
const viewOptions = [
  { label: 'Chart', value: 'chart', icon: 'pi pi-chart-line' },
  { label: 'Table', value: 'table', icon: 'pi pi-table' },
]

const isEmpty = computed(() => !props.labels.length)
const lastIndex = computed(() => props.labels.length - 1)
const isPartial = (index) => props.partialLast && index === lastIndex.value

const chartData = computed(() => ({
  labels: props.labels,
  datasets: props.series.map((s) => ({
    label: s.label,
    data: s.data,
    borderColor: colorOf(s),
    backgroundColor: colorOf(s),
    borderWidth: 2,
    pointRadius: 0,
    pointHoverRadius: 4,
    pointHoverBorderWidth: 2,
    pointHoverBorderColor: ink.value.ring,
    tension: 0.3,
    cubicInterpolationMode: 'monotone', // no overshoot below the 0 baseline between points
    segment: { borderDash: (ctx) => (isPartial(ctx.p1DataIndex) ? [4, 4] : undefined) },
    fill: false,
  })),
}))

const chartOptions = computed(() => ({
  maintainAspectRatio: false,
  animation: { duration: 250 },
  interaction: { mode: 'index', intersect: false },
  plugins: {
    legend: {
      display: props.series.length > 1,
      position: 'top',
      align: 'end',
      labels: { usePointStyle: true, pointStyle: 'line', boxWidth: 16, color: ink.value.legend, font: { size: 12 } },
    },
    tooltip: {
      backgroundColor: ink.value.tipBg,
      titleColor: ink.value.tipFg,
      bodyColor: ink.value.tipFg,
      padding: 10,
      boxPadding: 4,
      usePointStyle: true,
      callbacks: {
        label: (ctx) => ` ${ctx.dataset.label}: ${props.format(ctx.parsed.y)}${isPartial(ctx.dataIndex) ? ' (in progress)' : ''}`,
      },
    },
  },
  scales: {
    x: {
      grid: { display: false },
      border: { color: ink.value.axis },
      ticks: { color: ink.value.tick, maxTicksLimit: 8, maxRotation: 0, font: { size: 11 } },
    },
    y: {
      beginAtZero: true,
      grid: { color: ink.value.grid },
      border: { display: false },
      ticks: { color: ink.value.tick, maxTicksLimit: 5, font: { size: 11 }, callback: (v) => props.format(v) },
    },
  },
}))
</script>

<template>
  <AdminCard :title="title" :subtitle="subtitle">
    <template #actions>
      <SelectButton
        v-model="view"
        :options="viewOptions"
        option-label="label"
        option-value="value"
        :allow-empty="false"
        size="small"
        :aria-label="`${title} display mode`"
      >
        <template #option="{ option }">
          <i :class="option.icon" aria-hidden="true" />
          <span class="sr-only">{{ option.label }}</span>
        </template>
      </SelectButton>
    </template>
    <Skeleton v-if="loading" height="16rem" />
    <AdminEmptyState
      v-else-if="isEmpty"
      icon="pi pi-chart-line"
      title="No data in this window"
      message="Activity will appear here once chatbots receive queries."
    />
    <div v-else-if="view === 'chart'" class="h-64" role="img" :aria-label="`${title} chart. Switch to table view for exact values.`">
      <Chart type="line" :data="chartData" :options="chartOptions" class="h-full" />
    </div>
    <div v-else class="max-h-64 overflow-auto">
      <table class="w-full text-left text-sm">
        <caption class="sr-only">{{ title }}</caption>
        <thead class="sticky top-0 bg-surface text-xs text-muted">
          <tr>
            <th scope="col" class="py-2 pr-4 font-medium">Time</th>
            <th v-for="s in series" :key="s.key" scope="col" class="py-2 pr-4 text-right font-medium">{{ s.label }}</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-line tabular-nums text-fg-2">
          <tr v-for="(label, i) in labels" :key="i">
            <th scope="row" class="py-1.5 pr-4 font-normal text-muted">{{ label }}<span v-if="isPartial(i)"> (in progress)</span></th>
            <td v-for="s in series" :key="s.key" class="py-1.5 pr-4 text-right">{{ format(s.data[i]) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </AdminCard>
</template>
