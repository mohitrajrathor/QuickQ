<script setup>
import { ref, onMounted } from 'vue'
import { useToast } from 'primevue/usetoast'
import { useConfirm } from 'primevue/useconfirm'
import DataTable from 'primevue/datatable'
import Column from 'primevue/column'
import Button from 'primevue/button'
import EmptyState from '@/components/ui/EmptyState.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import NewKeyDialog from './NewKeyDialog.vue'
import ApiSnippets from './ApiSnippets.vue'
import { useChatbotStore } from '@/stores/chatbot'
import { getErrorMessage } from '@/utils/errors'
import { timeAgo, formatDateTime } from '@/utils/format'

const store = useChatbotStore()
const toast = useToast()
const confirm = useConfirm()
const dialogOpen = ref(false)
const loadError = ref('')

async function load() {
  loadError.value = ''
  try {
    await store.loadKeys()
  } catch (err) {
    loadError.value = getErrorMessage(err, 'Could not load API keys.')
  }
}

function revoke(key) {
  confirm.require({
    header: `Revoke “${key.key_name}”?`,
    message: 'Apps using this key will immediately get 401 errors. This cannot be undone.',
    icon: 'pi pi-exclamation-triangle',
    acceptProps: { label: 'Revoke key', severity: 'danger' },
    rejectProps: { label: 'Cancel', severity: 'secondary', text: true },
    accept: async () => {
      try {
        await store.revokeKey(key.id)
        toast.add({ severity: 'success', summary: 'Key revoked', life: 3000 })
      } catch (err) {
        toast.add({ severity: 'error', summary: 'Revoke failed', detail: getErrorMessage(err), life: 5000 })
      }
    },
  })
}

onMounted(load)
</script>

<template>
  <div class="space-y-8">
    <section aria-labelledby="keys-title">
      <div class="mb-3 flex items-end justify-between gap-2">
        <div>
          <h2 id="keys-title" class="text-base font-semibold text-fg">API keys</h2>
          <p class="mt-0.5 text-xs text-muted">Keys are stored hashed. Send one in the <code class="font-mono">X-API-Key</code> header.</p>
        </div>
        <Button label="Create key" icon="pi pi-plus" size="small" @click="dialogOpen = true" />
      </div>
      <div v-if="!store.keysLoaded && !loadError" class="qq-card space-y-3 p-4" aria-busy="true">
        <div v-for="i in 2" :key="i" class="h-8 animate-pulse rounded bg-subtle" />
      </div>
      <EmptyState v-else-if="loadError" icon="pi pi-exclamation-triangle" title="Couldn't load keys" :description="loadError" compact>
        <Button label="Try again" size="small" severity="secondary" outlined @click="load" />
      </EmptyState>
      <EmptyState v-else-if="!store.keys.length" icon="pi pi-key" title="No API keys yet" description="Create a key to call this chatbot from your own backend." compact>
        <Button label="Create key" icon="pi pi-plus" size="small" @click="dialogOpen = true" />
      </EmptyState>
      <div v-else class="qq-card overflow-x-auto">
        <DataTable :value="store.keys" data-key="id" size="small" class="text-sm" table-class="min-w-[560px]">
          <Column field="key_name" header="Name">
            <template #body="{ data }"><span class="font-medium text-fg">{{ data.key_name }}</span></template>
          </Column>
          <Column header="Status"><template #body="{ data }"><StatusBadge :status="data.is_active ? 'active' : 'revoked'" /></template></Column>
          <Column header="Created"><template #body="{ data }"><span class="text-muted" :title="formatDateTime(data.created_at)">{{ timeAgo(data.created_at) }}</span></template></Column>
          <Column header="Last used"><template #body="{ data }"><span class="text-muted">{{ data.last_used_at ? timeAgo(data.last_used_at) : 'Never' }}</span></template></Column>
          <Column header="" class="w-24">
            <template #body="{ data }">
              <Button v-if="data.is_active" label="Revoke" text size="small" severity="danger" :aria-label="`Revoke ${data.key_name}`" @click="revoke(data)" />
            </template>
          </Column>
        </DataTable>
      </div>
    </section>
    <ApiSnippets :chatbot-id="store.bot.id" />
    <NewKeyDialog v-model:visible="dialogOpen" />
  </div>
</template>
