<script setup>
import { computed, onMounted, ref } from 'vue'
import DataTable from 'primevue/datatable'
import Column from 'primevue/column'
import Button from 'primevue/button'
import Tag from 'primevue/tag'
import { useToast } from 'primevue/usetoast'
import { adminApi, adminErrorMessage } from '@/services/admin'
import AdminPageHeader from '@/components/admin/AdminPageHeader.vue'
import AdminErrorState from '@/components/admin/AdminErrorState.vue'
import AdminEmptyState from '@/components/admin/AdminEmptyState.vue'
import SearchField from '@/components/admin/SearchField.vue'
import ActiveTag from '@/components/admin/ActiveTag.vue'
import { useAdminTable } from '@/components/admin/useAdminTable'
import { useConfirmAsync } from '@/components/admin/useConfirmAsync'
import { formatDate, formatNumber } from '@/components/admin/format'

const toast = useToast()
const confirmAsync = useConfirmAsync()

const filters = ref({ search: '' })
const table = useAdminTable((p) => adminApi.listChatbots(p), { pageSize: 20, filters })
const { items, total, loading, error, rows, page } = table
const busyId = ref(null)
const first = computed(() => (page.value - 1) * rows.value)

const ACCESS = {
  public: { label: 'Public', icon: 'pi pi-globe', severity: 'info' },
  restricted: { label: 'Restricted', icon: 'pi pi-lock', severity: 'warn' },
  private: { label: 'Private', icon: 'pi pi-lock', severity: 'secondary' },
}
const accessOf = (t) => ACCESS[t] || { label: t || 'Unknown', icon: 'pi pi-question', severity: 'secondary' }

async function toggle(bot) {
  const deactivate = bot.is_active
  const ok = await confirmAsync({
    header: deactivate ? 'Deactivate chatbot?' : 'Activate chatbot?',
    message: deactivate
      ? `"${bot.name}" will stop answering on the web widget and API until reactivated. Its documents are kept.`
      : `"${bot.name}" will start answering queries again.`,
    acceptLabel: deactivate ? 'Deactivate' : 'Activate',
    danger: deactivate,
  })
  if (!ok) return
  busyId.value = bot.id
  try {
    const updated = await adminApi.updateChatbot(bot.id, { is_active: !deactivate })
    table.replaceItem({ id: bot.id, is_active: !deactivate, ...(updated || {}) })
    toast.add({ severity: 'success', summary: deactivate ? 'Chatbot deactivated' : 'Chatbot activated', detail: bot.name, life: 3000 })
  } catch (err) {
    toast.add({ severity: 'error', summary: 'Update failed', detail: adminErrorMessage(err), life: 5000 })
  } finally {
    busyId.value = null
  }
}

onMounted(table.load)
</script>

<template>
  <div>
    <AdminPageHeader title="Chatbots" :description="`${formatNumber(total)} chatbots across all tenants`">
      <template #actions>
        <SearchField v-model="filters.search" placeholder="Search by name or owner…" label="Search chatbots" />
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
        :rows-per-page-options="[10, 20, 50]"
        :loading="loading"
        data-key="id"
        size="small"
        striped-rows
        table-class="min-w-[52rem]"
        aria-label="Chatbots"
        @page="table.onPage"
      >
        <template #empty>
          <AdminEmptyState
            icon="pi pi-comments"
            :title="filters.search ? 'No chatbots match your search' : 'No chatbots yet'"
            :message="filters.search ? 'Try a different name or owner email.' : ''"
          />
        </template>
        <Column header="Chatbot">
          <template #body="{ data }">
            <p class="font-medium text-fg">{{ data.name }}</p>
            <p class="font-mono text-xs text-muted">{{ data.id }}</p>
          </template>
        </Column>
        <Column field="owner_email" header="Owner" />
        <Column header="Access">
          <template #body="{ data }">
            <Tag :value="accessOf(data.access_type).label" :icon="accessOf(data.access_type).icon" :severity="accessOf(data.access_type).severity" />
          </template>
        </Column>
        <Column header="Status"><template #body="{ data }"><ActiveTag :active="data.is_active" /></template></Column>
        <Column header="Docs" header-class="[&>div]:justify-end" body-class="text-right tabular-nums">
          <template #body="{ data }">{{ formatNumber(data.documents) }}</template>
        </Column>
        <Column header="Queries" header-class="[&>div]:justify-end" body-class="text-right tabular-nums">
          <template #body="{ data }">{{ formatNumber(data.queries) }}</template>
        </Column>
        <Column header="Created"><template #body="{ data }">{{ formatDate(data.created_at) }}</template></Column>
        <Column header="Actions" header-class="[&>div]:justify-end">
          <template #body="{ data }">
            <div class="flex justify-end">
              <Button
                size="small"
                text
                :severity="data.is_active ? 'danger' : 'success'"
                :icon="data.is_active ? 'pi pi-pause-circle' : 'pi pi-play-circle'"
                :label="data.is_active ? 'Deactivate' : 'Activate'"
                :loading="busyId === data.id"
                :aria-label="`${data.is_active ? 'Deactivate' : 'Activate'} ${data.name}`"
                @click="toggle(data)"
              />
            </div>
          </template>
        </Column>
      </DataTable>
    </div>
  </div>
</template>
