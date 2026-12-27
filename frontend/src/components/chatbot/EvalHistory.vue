<script setup>
import DataTable from 'primevue/datatable'
import Column from 'primevue/column'
import Button from 'primevue/button'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { RAGAS_METRICS, avgKey, scoreTone, isDone } from './evalMetrics'
import { formatScore, formatDateTime, timeAgo } from '@/utils/format'

defineProps({
  runs: { type: Array, required: true },
  details: { type: Object, required: true },
  selectedId: { type: String, default: '' },
})
const emit = defineEmits(['select', 'resume'])
</script>

<template>
  <div class="qq-card overflow-x-auto">
    <DataTable :value="runs" data-key="id" size="small" class="text-sm" table-class="min-w-[720px]" paginator :rows="8" :always-show-paginator="false">
      <Column header="Run">
        <template #body="{ data }"><span class="text-fg" :title="formatDateTime(data.created_at)">{{ timeAgo(data.created_at) }}</span></template>
      </Column>
      <Column header="Status">
        <template #body="{ data }">
          <span class="inline-flex items-center gap-2">
            <StatusBadge :status="data.status" />
            <span v-if="data.mode === 'agentic'" class="text-xs text-muted">agentic</span>
          </span>
          <p v-if="data.status === 'failed' && data.error_message" class="mt-1 max-w-xs truncate text-xs text-muted" :title="data.error_message">{{ data.error_message }}</p>
        </template>
      </Column>
      <Column v-for="m in RAGAS_METRICS" :key="m.key" :header="m.label">
        <template #body="{ data }">
          <span class="font-mono tabular-nums" :class="scoreTone(details[data.id]?.[avgKey(m.key)])">{{ formatScore(details[data.id]?.[avgKey(m.key)]) }}</span>
        </template>
      </Column>
      <Column header="" class="w-24">
        <template #body="{ data }">
          <Button
            v-if="isDone(data.status)"
            :label="selectedId === data.id ? 'Viewing' : 'Details'"
            size="small"
            text
            :severity="selectedId === data.id ? 'primary' : 'secondary'"
            :aria-pressed="selectedId === data.id"
            @click="emit('select', data.id)"
          />
          <Button
            v-else-if="data.status === 'failed'"
            label="Resume"
            icon="pi pi-replay"
            size="small"
            text
            severity="secondary"
            :aria-label="`Resume evaluation run from ${timeAgo(data.created_at)}`"
            @click="emit('resume', data.id)"
          />
        </template>
      </Column>
    </DataTable>
  </div>
</template>
