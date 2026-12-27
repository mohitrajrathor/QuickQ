<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useToast } from 'primevue/usetoast'
import { useConfirm } from 'primevue/useconfirm'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import IconField from 'primevue/iconfield'
import InputIcon from 'primevue/inputicon'
import PageHeader from '@/components/ui/PageHeader.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import ChatbotCard from '@/components/dashboard/ChatbotCard.vue'
import CreateChatbotDialog from '@/components/dashboard/CreateChatbotDialog.vue'
import OnboardingChecklist from '@/components/dashboard/OnboardingChecklist.vue'
import { chatbotService } from '@/services/chatbots'
import { documentService } from '@/services/documents'
import { useUiStore } from '@/stores/ui'
import { useHotkey } from '@/composables/useHotkey'
import { getErrorMessage } from '@/utils/errors'

const router = useRouter()
const toast = useToast()
const confirm = useConfirm()
const ui = useUiStore()

const bots = ref([])
const docCounts = ref({})
const loading = ref(true)
const loadError = ref('')
const search = ref('')
const access = ref('all')
const createOpen = ref(false)
const searchInput = ref(null)

const FILTERS = [
  { value: 'all', label: 'All' },
  { value: 'public', label: 'Public' },
  { value: 'restricted', label: 'Restricted' },
]

const filtered = computed(() => {
  const q = search.value.trim().toLowerCase()
  return bots.value
    .filter((b) => access.value === 'all' || b.access_type === access.value)
    .filter((b) => !q || b.name.toLowerCase().includes(q) || b.instructions?.toLowerCase().includes(q))
    .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
})
const hasDocument = computed(() => Object.values(docCounts.value).some((n) => n > 0))

async function loadCounts(list) {
  const results = await Promise.allSettled(
    list.map((b) => (b.document_count != null ? Promise.resolve(b.document_count) : documentService.list(b.id).then((d) => d.length))),
  )
  const counts = {}
  list.forEach((b, i) => (counts[b.id] = results[i].status === 'fulfilled' ? results[i].value : 0))
  docCounts.value = counts
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    bots.value = await chatbotService.list()
    loadCounts(bots.value)
  } catch (err) {
    loadError.value = getErrorMessage(err, 'Could not load your chatbots.')
  } finally {
    loading.value = false
  }
}

function open(bot, tab = 'overview') {
  router.push(`/dashboard/chatbots/${bot.id}${tab === 'overview' ? '' : `/${tab}`}`)
}

function onCreated(bot) {
  toast.add({ severity: 'success', summary: 'Chatbot created', detail: 'Next, add documents to its knowledge base.', life: 4000 })
  open(bot, 'knowledge')
}

async function copyLink(bot) {
  try {
    await navigator.clipboard.writeText(`${window.location.origin}/chat/${bot.id}`)
    toast.add({ severity: 'success', summary: 'Chat link copied', life: 2000 })
  } catch {
    toast.add({ severity: 'warn', summary: 'Copy failed', life: 3000 })
  }
}

function remove(bot) {
  confirm.require({
    header: `Delete “${bot.name}”?`,
    message: 'This permanently deletes the chatbot, its documents, embeddings and API keys. This cannot be undone.',
    icon: 'pi pi-exclamation-triangle',
    acceptProps: { label: 'Delete chatbot', severity: 'danger' },
    rejectProps: { label: 'Cancel', severity: 'secondary', text: true },
    accept: async () => {
      try {
        await chatbotService.remove(bot.id)
        bots.value = bots.value.filter((b) => b.id !== bot.id)
        toast.add({ severity: 'success', summary: 'Chatbot deleted', life: 3000 })
      } catch (err) {
        toast.add({ severity: 'error', summary: 'Delete failed', detail: getErrorMessage(err), life: 5000 })
      }
    },
  })
}

useHotkey('/', () => searchInput.value?.$el?.focus())
useHotkey('n', () => (createOpen.value = true))
ui.setCrumbs([{ label: 'Chatbots' }])
onMounted(load)
</script>

<template>
  <div>
    <PageHeader title="Chatbots" description="Each chatbot has its own knowledge base, instructions, API keys and evaluations.">
      <template v-if="bots.length || loading || loadError" #actions>
        <Button label="New chatbot" icon="pi pi-plus" size="small" v-tooltip.bottom="'Shortcut: N'" @click="createOpen = true" />
      </template>
    </PageHeader>

    <OnboardingChecklist
      v-if="!loading && !loadError"
      :has-chatbot="bots.length > 0"
      :has-document="hasDocument"
      :first-chatbot-id="bots[0]?.id || ''"
      @create="createOpen = true"
    />

    <div v-if="bots.length" class="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center">
      <IconField class="sm:w-72">
        <InputIcon class="pi pi-search" />
        <InputText ref="searchInput" v-model="search" placeholder="Search chatbots" aria-label="Search chatbots" class="w-full" size="small" />
      </IconField>
      <div role="radiogroup" aria-label="Filter by access" class="inline-flex rounded-md border border-line bg-surface p-0.5">
        <button
          v-for="f in FILTERS"
          :key="f.value"
          type="button"
          role="radio"
          :aria-checked="access === f.value"
          class="rounded px-3 py-1 text-xs font-medium transition-colors"
          :class="access === f.value ? 'bg-subtle text-fg' : 'text-muted hover:text-fg'"
          @click="access = f.value"
        >
          {{ f.label }}
        </button>
      </div>
      <p class="text-xs text-muted sm:ml-auto" aria-live="polite">{{ filtered.length }} of {{ bots.length }} chatbots</p>
    </div>

    <div v-if="loading" class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" aria-busy="true" aria-label="Loading chatbots">
      <div v-for="i in 3" :key="i" class="qq-card h-[164px] animate-pulse p-5">
        <div class="flex gap-3"><div class="h-9 w-9 rounded-md bg-subtle" /><div class="flex-1 space-y-2"><div class="h-3 w-1/2 rounded bg-subtle" /><div class="h-3 w-1/3 rounded bg-subtle" /></div></div>
        <div class="mt-5 h-3 w-full rounded bg-subtle" />
      </div>
    </div>

    <EmptyState v-else-if="loadError" icon="pi pi-exclamation-triangle" title="Couldn't load chatbots" :description="loadError">
      <Button label="Try again" icon="pi pi-refresh" severity="secondary" outlined size="small" @click="load" />
    </EmptyState>

    <EmptyState
      v-else-if="!bots.length"
      icon="pi pi-comments"
      title="Create your first chatbot"
      description="A chatbot answers questions from documents you upload, with citations. It takes about two minutes."
    >
      <Button label="New chatbot" icon="pi pi-plus" @click="createOpen = true" />
    </EmptyState>

    <EmptyState v-else-if="!filtered.length" icon="pi pi-search" title="No matching chatbots" description="Try a different search or filter." compact>
      <Button label="Clear filters" severity="secondary" text size="small" @click="(search = ''), (access = 'all')" />
    </EmptyState>

    <div v-else class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <ChatbotCard
        v-for="bot in filtered"
        :key="bot.id"
        :bot="bot"
        :doc-count="docCounts[bot.id] ?? null"
        @open="(tab) => open(bot, tab)"
        @delete="remove(bot)"
        @copy-link="copyLink(bot)"
      />
    </div>

    <CreateChatbotDialog v-model:visible="createOpen" @created="onCreated" />
  </div>
</template>
