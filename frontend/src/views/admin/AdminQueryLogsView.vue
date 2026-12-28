<script setup>
import { computed, onMounted, ref } from 'vue'
import DataTable from 'primevue/datatable'
import Column from 'primevue/column'
import Tag from 'primevue/tag'
import Tooltip from 'primevue/tooltip'
import { adminApi } from '@/services/admin'
import AdminPageHeader from '@/components/admin/AdminPageHeader.vue'
import AdminErrorState from '@/components/admin/AdminErrorState.vue'
import AdminEmptyState from '@/components/admin/AdminEmptyState.vue'
import QueryLogFilters from '@/components/admin/QueryLogFilters.vue'
import { useAdminTable } from '@/components/admin/useAdminTable'
import { QUERY_STATUS, formatDateTime, formatLatency, formatNumber } from '@/components/admin/format'

const vTooltip = Tooltip
const filters = ref({ status: null, mode: null })
const table = useAdminTable((p) => adminApi.listQueryLogs(p), { pageSize: 25, filters, debounceMs: 0 })
const { items, total, loading, error, rows, page } = table
const first = computed(() => (page.value - 1) * rows.value)
const hasFilters = computed(() => !!(filters.value.status || filters.value.mode))

const statusOf = (s) => QUERY_STATUS[s] || { label: s, severity: 'secondary', icon: 'pi pi-circle' }
// Highlight slow queries so outliers stand out when scanning.
const latencyClass = (ms) =>
  ms >= 8000 ? 'text-red-700 dark:text-red-400 font-medium' : ms >= 4000 ? 'text-amber-700 dark:text-amber-400' : 'text-fg-2'

onMounted(table.load)
</script>

<template>
  <div>
    <AdminPageHeader
      title="Query logs"
      :description="`${formatNumber(total)} ${hasFilters ? 'matching' : 'recorded'} queries with outcome, latency and model.`"
    >
      <template #actions>
        <QueryLogFilters v-model="filters" :loading="loading" @refresh="table.load" />
      </template>
    </AdminPageHeader>

    <AdminErrorState v-if="error && !items.length" :message="error" :retrying="loading" @retry="table.load" />

    <div v-else class="overflow-hidden rounded-lg border border-line bg-surface">
      <DataTable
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
        striped-rows
        table-class="min-w-[60rem]"
        aria-label="Query logs"
        @page="table.onPage"
      >
        <template #empty>
          <AdminEmptyState
            icon="pi pi-list"
            :title="hasFilters ? 'No queries match these filters' : 'No queries logged yet'"
            :message="hasFilters ? 'Clear the filters to see all queries.' : 'Queries from the web widget and API appear here.'"
          />
        </template>
        <Column header="Time">
          <template #body="{ data }"><span class="whitespace-nowrap text-fg-2">{{ formatDateTime(data.created_at) }}</span></template>
        </Column>
        <Column header="Chatbot">
          <template #body="{ data }"><span class="font-medium text-fg">{{ data.chatbot_name || '—' }}</span></template>
        </Column>
        <Column header="Channel">
          <template #body="{ data }">
            <span class="inline-flex items-center gap-1.5 text-fg-2">
              <i :class="data.channel === 'api' ? 'pi pi-code' : 'pi pi-globe'" class="text-xs" aria-hidden="true" />
              {{ data.channel === 'api' ? 'API' : 'Web' }}
            </span>
          </template>
        </Column>
        <Column header="Mode">
          <template #body="{ data }">
            <Tag :value="data.mode === 'agentic' ? 'Agentic' : 'Standard'" :severity="data.mode === 'agentic' ? 'contrast' : 'secondary'" />
          </template>
        </Column>
        <Column header="Status">
          <template #body="{ data }">
            <Tag :value="statusOf(data.status).label" :severity="statusOf(data.status).severity" :icon="statusOf(data.status).icon" />
          </template>
        </Column>
        <Column header="Latency" header-class="[&>div]:justify-end" body-class="text-right">
          <template #body="{ data }">
            <span :class="['tabular-nums', latencyClass(data.latency_ms)]">{{ formatLatency(data.latency_ms) }}</span>
          </template>
        </Column>
        <Column header="Model">
          <template #body="{ data }">
            <div class="flex items-center gap-1.5">
              <span class="font-mono text-xs text-fg-2">{{ data.model || '—' }}</span>
              <Tag v-if="data.provider === 'nim'" value="NIM" severity="danger" icon="pi pi-clock" v-tooltip.top="'Both Groq models failed; answered by the slow NVIDIA NIM backup'" />
              <Tag v-else-if="data.fallback_used" value="Fallback" severity="warn" icon="pi pi-sync" v-tooltip.top="'Primary model failed; answered by fallback model'" />
            </div>
          </template>
        </Column>
        <Column header="Guardrail">
          <template #body="{ data }">
            <span v-if="data.guardrail_reason" class="block max-w-[14rem] truncate text-xs text-amber-800 dark:text-amber-300" :title="data.guardrail_reason">{{ data.guardrail_reason }}</span>
            <span v-else class="text-muted">—</span>
          </template>
        </Column>
      </DataTable>
    </div>
  </div>
</template>
