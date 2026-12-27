<script setup>
import { computed, onMounted, ref } from 'vue'
import DataTable from 'primevue/datatable'
import Column from 'primevue/column'
import Button from 'primevue/button'
import Tag from 'primevue/tag'
import { adminApi } from '@/services/admin'
import AdminPageHeader from '@/components/admin/AdminPageHeader.vue'
import AdminErrorState from '@/components/admin/AdminErrorState.vue'
import AdminEmptyState from '@/components/admin/AdminEmptyState.vue'
import AuditDetails from '@/components/admin/AuditDetails.vue'
import { useAdminTable } from '@/components/admin/useAdminTable'
import { formatDateTime, formatNumber } from '@/components/admin/format'

const table = useAdminTable((p) => adminApi.listAuditLogs(p), { pageSize: 25 })
const { items, total, loading, error, rows, page } = table
const first = computed(() => (page.value - 1) * rows.value)
const expandedRows = ref({})

// Colour actions by family so destructive changes stand out; text always shown.
function actionSeverity(action = '') {
  if (/deactivat|revoke|delete|disable|maintenance/i.test(action)) return 'danger'
  if (/settings/i.test(action)) return 'info'
  if (/activat|grant|enable|create/i.test(action)) return 'success'
  return 'secondary'
}

onMounted(table.load)
</script>

<template>
  <div>
    <AdminPageHeader
      title="Audit log"
      :description="`${formatNumber(total)} recorded admin actions: settings changes and user or chatbot updates.`"
    >
      <template #actions>
        <Button icon="pi pi-refresh" label="Refresh" size="small" severity="secondary" outlined :loading="loading" @click="table.load" />
      </template>
    </AdminPageHeader>

    <AdminErrorState v-if="error && !items.length" :message="error" :retrying="loading" @retry="table.load" />

    <div v-else class="overflow-hidden rounded-lg border border-line bg-surface">
      <DataTable
        v-model:expanded-rows="expandedRows"
        :value="items"
        lazy
        paginator
        :rows="rows"
        :first="first"
        :total-records="total"
        :rows-per-page-options="[25, 50, 100]"
        :loading="loading"
        data-key="id"
        size="small"
        table-class="min-w-[48rem]"
        aria-label="Audit log"
        @page="table.onPage"
      >
        <template #empty>
          <AdminEmptyState icon="pi pi-history" title="No admin actions yet" message="Settings changes and user or chatbot updates will be recorded here." />
        </template>
        <Column expander header-class="w-10" />
        <Column header="Time">
          <template #body="{ data }"><span class="whitespace-nowrap text-fg-2">{{ formatDateTime(data.created_at) }}</span></template>
        </Column>
        <Column field="actor_email" header="Actor">
          <template #body="{ data }"><span class="font-medium text-fg">{{ data.actor_email || 'system' }}</span></template>
        </Column>
        <Column header="Action">
          <template #body="{ data }"><Tag :value="data.action" :severity="actionSeverity(data.action)" class="font-mono" /></template>
        </Column>
        <Column header="Target">
          <template #body="{ data }"><span class="font-mono text-xs text-fg-2">{{ data.target || '—' }}</span></template>
        </Column>
        <Column header="Details"><template #body="{ data }"><AuditDetails :details="data.details" /></template></Column>
        <template #expansion="{ data }">
          <div class="px-2 py-1"><AuditDetails :details="data.details" full /></div>
        </template>
      </DataTable>
    </div>
  </div>
</template>
