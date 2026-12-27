<script setup>
import { computed, onMounted, ref } from 'vue'
import DataTable from 'primevue/datatable'
import Column from 'primevue/column'
import Tag from 'primevue/tag'
import { useToast } from 'primevue/usetoast'
import { adminApi, adminErrorMessage } from '@/services/admin'
import { useAuthStore } from '@/stores/auth'
import AdminPageHeader from '@/components/admin/AdminPageHeader.vue'
import AdminErrorState from '@/components/admin/AdminErrorState.vue'
import AdminEmptyState from '@/components/admin/AdminEmptyState.vue'
import SearchField from '@/components/admin/SearchField.vue'
import ActiveTag from '@/components/admin/ActiveTag.vue'
import UserActions from '@/components/admin/UserActions.vue'
import { useAdminTable } from '@/components/admin/useAdminTable'
import { useConfirmAsync } from '@/components/admin/useConfirmAsync'
import { formatDate, formatNumber } from '@/components/admin/format'

const toast = useToast()
const auth = useAuthStore()
const confirmAsync = useConfirmAsync()

const filters = ref({ search: '' })
const table = useAdminTable((p) => adminApi.listUsers(p), { pageSize: 20, filters })
const { items, total, loading, error, rows, page } = table
const busyId = ref(null)
const first = computed(() => (page.value - 1) * rows.value)
const selfId = computed(() => auth.user?.id)

async function applyChange(user, patch, { header, message, acceptLabel, danger, success }) {
  const ok = await confirmAsync({ header, message, acceptLabel, danger })
  if (!ok) return
  busyId.value = user.id
  try {
    const updated = await adminApi.updateUser(user.id, patch)
    table.replaceItem({ id: user.id, ...patch, ...(updated || {}) })
    toast.add({ severity: 'success', summary: success, detail: user.email, life: 3000 })
  } catch (err) {
    toast.add({ severity: 'error', summary: 'Update failed', detail: adminErrorMessage(err), life: 5000 })
  } finally {
    busyId.value = null
  }
}

function toggleActive(user) {
  const deactivate = user.is_active
  applyChange(user, { is_active: !deactivate }, {
    header: deactivate ? 'Deactivate user?' : 'Activate user?',
    message: deactivate
      ? `${user.email} will no longer be able to sign in until reactivated.`
      : `${user.email} will regain access to their account.`,
    acceptLabel: deactivate ? 'Deactivate' : 'Activate',
    danger: deactivate,
    success: deactivate ? 'User deactivated' : 'User activated',
  })
}

function toggleAdmin(user) {
  const revoke = user.is_admin
  applyChange(user, { is_admin: !revoke }, {
    header: revoke ? 'Revoke admin access?' : 'Grant admin access?',
    message: revoke
      ? `${user.email} will lose access to the admin console.`
      : `${user.email} will be able to view all platform data and change platform settings.`,
    acceptLabel: revoke ? 'Revoke admin' : 'Grant admin',
    danger: !revoke,
    success: revoke ? 'Admin access revoked' : 'Admin access granted',
  })
}

onMounted(table.load)
</script>

<template>
  <div>
    <AdminPageHeader title="Users" :description="`${formatNumber(total)} registered accounts`">
      <template #actions>
        <SearchField v-model="filters.search" placeholder="Search by email…" label="Search users by email" />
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
        table-class="min-w-[48rem]"
        aria-label="Users"
        @page="table.onPage"
      >
        <template #empty>
          <AdminEmptyState
            icon="pi pi-users"
            :title="filters.search ? 'No users match your search' : 'No users yet'"
            :message="filters.search ? 'Try a different email or clear the search.' : ''"
          />
        </template>
        <Column field="email" header="Email">
          <template #body="{ data }">
            <div class="flex items-center gap-2">
              <span class="font-medium text-fg">{{ data.email }}</span>
              <Tag v-if="data.id === selfId" value="You" severity="info" />
            </div>
          </template>
        </Column>
        <Column header="Status"><template #body="{ data }"><ActiveTag :active="data.is_active" /></template></Column>
        <Column header="Role">
          <template #body="{ data }">
            <Tag v-if="data.is_admin" value="Admin" icon="pi pi-shield" />
            <span v-else class="text-sm text-muted">Member</span>
          </template>
        </Column>
        <Column field="chatbots" header="Chatbots" header-class="[&>div]:justify-end" body-class="text-right tabular-nums" />
        <Column header="Queries" header-class="[&>div]:justify-end" body-class="text-right tabular-nums">
          <template #body="{ data }">{{ formatNumber(data.queries) }}</template>
        </Column>
        <Column header="Joined"><template #body="{ data }">{{ formatDate(data.created_at) }}</template></Column>
        <Column header="Actions" header-class="[&>div]:justify-end">
          <template #body="{ data }">
            <UserActions
              :user="data"
              :is-self="data.id === selfId"
              :busy="busyId === data.id"
              @toggle-active="toggleActive"
              @toggle-admin="toggleAdmin"
            />
          </template>
        </Column>
      </DataTable>
    </div>
  </div>
</template>
