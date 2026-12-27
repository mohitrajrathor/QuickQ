<script setup>
import { computed } from 'vue'
import Select from 'primevue/select'
import Button from 'primevue/button'
import { QUERY_STATUS } from './format'

const model = defineModel({ type: Object, required: true })
defineProps({ loading: { type: Boolean, default: false } })
defineEmits(['refresh'])

const statusOptions = [
  { label: 'All statuses', value: null },
  ...Object.entries(QUERY_STATUS).map(([value, s]) => ({ label: s.label, value })),
]
const modeOptions = [
  { label: 'All modes', value: null },
  { label: 'Standard', value: 'standard' },
  { label: 'Agentic', value: 'agentic' },
]
const hasFilters = computed(() => !!(model.value.status || model.value.mode))
function clear() {
  model.value = { ...model.value, status: null, mode: null }
}
</script>

<template>
  <div class="flex flex-wrap items-center gap-2" role="group" aria-label="Query log filters">
    <Select
      v-model="model.status"
      :options="statusOptions"
      option-label="label"
      option-value="value"
      size="small"
      class="w-44"
      placeholder="All statuses"
      aria-label="Filter by status"
    />
    <Select
      v-model="model.mode"
      :options="modeOptions"
      option-label="label"
      option-value="value"
      size="small"
      class="w-36"
      placeholder="All modes"
      aria-label="Filter by mode"
    />
    <Button v-if="hasFilters" label="Clear" icon="pi pi-filter-slash" size="small" text severity="secondary" @click="clear" />
    <Button
      icon="pi pi-refresh"
      size="small"
      severity="secondary"
      outlined
      aria-label="Refresh logs"
      :loading="loading"
      @click="$emit('refresh')"
    />
  </div>
</template>
