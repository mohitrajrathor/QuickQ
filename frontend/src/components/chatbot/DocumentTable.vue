<script setup>
import DataTable from 'primevue/datatable'
import Column from 'primevue/column'
import Button from 'primevue/button'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { formatBytes, timeAgo, formatDateTime } from '@/utils/format'

defineProps({
  documents: { type: Array, required: true },
  busyId: { type: String, default: '' },
})
const emit = defineEmits(['retry', 'delete'])

const ICON = { pdf: 'pi pi-file-pdf', docx: 'pi pi-file-word', txt: 'pi pi-file', url: 'pi pi-globe' }
const name = (d) => d.filename || d.source_url || 'Untitled'
</script>

<template>
  <DataTable :value="documents" data-key="id" size="small" striped-rows paginator :rows="10" :always-show-paginator="false" class="text-sm" table-class="min-w-[640px]">
    <Column header="Document">
      <template #body="{ data }">
        <div class="flex min-w-0 items-center gap-2.5">
          <i :class="ICON[data.file_type] || 'pi pi-file'" class="text-sm text-muted" aria-hidden="true" />
          <div class="min-w-0">
            <a v-if="data.file_type === 'url'" :href="data.source_url" target="_blank" rel="noopener noreferrer" class="block max-w-[320px] truncate text-fg hover:underline">{{ name(data) }}</a>
            <span v-else class="block max-w-[320px] truncate text-fg">{{ name(data) }}</span>
            <p v-if="data.status === 'failed' && data.error_message" class="max-w-[360px] truncate text-xs text-red-600 dark:text-red-400" :title="data.error_message">
              {{ data.error_message }}
            </p>
          </div>
        </div>
      </template>
    </Column>
    <Column header="Type" class="w-20">
      <template #body="{ data }"><span class="text-xs uppercase text-muted">{{ data.file_type }}</span></template>
    </Column>
    <Column header="Size" class="w-24">
      <template #body="{ data }"><span class="tabular-nums text-muted">{{ data.file_type === 'url' ? '—' : formatBytes(data.size_bytes) }}</span></template>
    </Column>
    <Column header="Status" class="w-32">
      <template #body="{ data }"><StatusBadge :status="data.status" /></template>
    </Column>
    <Column header="Added" class="w-32">
      <template #body="{ data }"><span class="text-muted" :title="formatDateTime(data.created_at)">{{ timeAgo(data.created_at) }}</span></template>
    </Column>
    <Column header="" class="w-24">
      <template #body="{ data }">
        <div class="flex justify-end gap-1">
          <Button
            v-if="data.status === 'failed'"
            icon="pi pi-refresh"
            text
            rounded
            size="small"
            severity="secondary"
            :loading="busyId === data.id"
            :aria-label="`Retry ${name(data)}`"
            v-tooltip.top="'Retry indexing'"
            @click="emit('retry', data)"
          />
          <Button
            icon="pi pi-trash"
            text
            rounded
            size="small"
            severity="danger"
            :disabled="busyId === data.id"
            :aria-label="`Delete ${name(data)}`"
            v-tooltip.top="'Delete'"
            @click="emit('delete', data)"
          />
        </div>
      </template>
    </Column>
  </DataTable>
</template>
