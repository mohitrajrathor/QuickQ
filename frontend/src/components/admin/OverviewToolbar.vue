<script setup>
import Button from 'primevue/button'
import SelectButton from 'primevue/selectbutton'
import Tooltip from 'primevue/tooltip'

const vTooltip = Tooltip
const range = defineModel('range', { type: String, required: true })
defineProps({
  refreshing: { type: Boolean, default: false },
  lastUpdated: { type: [Number, null], default: null },
  lastUpdatedLabel: { type: String, default: '' },
})
defineEmits(['refresh'])

const RANGES = [
  { label: '24h', value: '24h' },
  { label: '7d', value: '7d' },
  { label: '30d', value: '30d' },
]
</script>

<template>
  <span class="flex items-center gap-1.5 text-xs text-muted" aria-live="polite">
    <span
      :class="['h-1.5 w-1.5 rounded-full', refreshing ? 'animate-pulse bg-indigo-500' : 'bg-emerald-500']"
      aria-hidden="true"
    />
    <span v-if="lastUpdated">Updated {{ lastUpdatedLabel }} · auto-refresh 30s</span>
    <span v-else>Loading…</span>
  </span>
  <SelectButton
    v-model="range"
    :options="RANGES"
    option-label="label"
    option-value="value"
    :allow-empty="false"
    size="small"
    aria-label="Time range"
  />
  <Button
    v-tooltip.bottom="'Refresh now'"
    icon="pi pi-refresh"
    size="small"
    severity="secondary"
    outlined
    aria-label="Refresh now"
    :loading="refreshing"
    @click="$emit('refresh')"
  />
</template>
