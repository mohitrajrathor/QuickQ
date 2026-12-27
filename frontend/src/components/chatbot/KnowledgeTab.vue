<script setup>
import { ref, computed, onMounted } from 'vue'
import { useToast } from 'primevue/usetoast'
import { useConfirm } from 'primevue/useconfirm'
import Button from 'primevue/button'
import DocumentUploader from './DocumentUploader.vue'
import DocumentTable from './DocumentTable.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { documentService } from '@/services/documents'
import { useChatbotStore } from '@/stores/chatbot'
import { getErrorMessage } from '@/utils/errors'
import { formatBytes } from '@/utils/format'
import { fileCache } from './fileCache'

const store = useChatbotStore()
const toast = useToast()
const confirm = useConfirm()
const uploader = ref(null)
const loadError = ref('')
const busyId = ref('')

const totalSize = computed(() => store.documents.reduce((s, d) => s + (d.file_type === 'url' ? 0 : d.size_bytes || 0), 0))

async function load() {
  loadError.value = ''
  try {
    await store.loadDocuments()
  } catch (err) {
    loadError.value = getErrorMessage(err, 'Could not load documents.')
  }
}

async function retry(doc) {
  busyId.value = doc.id
  try {
    let replacement = null
    if (doc.file_type === 'url') {
      replacement = await documentService.ingestUrl(store.bot.id, doc.source_url)
      store.upsertDocument(replacement)
    } else if (fileCache.has(doc.id)) {
      replacement = await uploader.value.uploadOne(fileCache.get(doc.id))
    } else {
      toast.add({ severity: 'info', summary: 'Re-upload needed', detail: `Drop “${doc.filename}” into the upload area again to retry.`, life: 6000 })
      return
    }
    if (replacement) {
      await store.removeDocument(doc.id)
      fileCache.delete(doc.id)
      toast.add({ severity: 'success', summary: 'Retrying', detail: 'The document was queued for indexing again.', life: 3000 })
    }
  } catch (err) {
    toast.add({ severity: 'error', summary: 'Retry failed', detail: getErrorMessage(err), life: 5000 })
  } finally {
    busyId.value = ''
  }
}

function remove(doc) {
  confirm.require({
    header: 'Delete document?',
    message: `“${doc.filename || doc.source_url}” and its embeddings will be removed. The chatbot will stop citing it.`,
    icon: 'pi pi-exclamation-triangle',
    acceptProps: { label: 'Delete', severity: 'danger' },
    rejectProps: { label: 'Cancel', severity: 'secondary', text: true },
    accept: async () => {
      busyId.value = doc.id
      try {
        await store.removeDocument(doc.id)
        toast.add({ severity: 'success', summary: 'Document deleted', life: 3000 })
      } catch (err) {
        toast.add({ severity: 'error', summary: 'Delete failed', detail: getErrorMessage(err), life: 5000 })
      } finally {
        busyId.value = ''
      }
    },
  })
}

onMounted(load)
</script>

<template>
  <div class="space-y-6">
    <DocumentUploader ref="uploader" />

    <section aria-labelledby="docs-title">
      <div class="mb-3 flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 id="docs-title" class="text-base font-semibold text-fg">Documents</h2>
          <p class="mt-0.5 text-xs text-muted">
            {{ store.documents.length }} total · {{ store.readyDocs.length }} ready · {{ formatBytes(totalSize) }} stored
            <span v-if="store.processingDocs.length" class="ml-1 inline-flex items-center gap-1 text-amber-700 dark:text-amber-300">
              <i class="pi pi-spin pi-spinner text-[10px]" aria-hidden="true" /> {{ store.processingDocs.length }} indexing, refreshing automatically
            </span>
          </p>
        </div>
        <Button label="Refresh" icon="pi pi-refresh" size="small" text severity="secondary" @click="load" />
      </div>

      <div v-if="!store.docsLoaded && !loadError" class="qq-card space-y-3 p-4" aria-busy="true">
        <div v-for="i in 3" :key="i" class="h-8 animate-pulse rounded bg-subtle" />
      </div>
      <EmptyState v-else-if="loadError" icon="pi pi-exclamation-triangle" title="Couldn't load documents" :description="loadError" compact>
        <Button label="Try again" size="small" severity="secondary" outlined @click="load" />
      </EmptyState>
      <EmptyState v-else-if="!store.documents.length" icon="pi pi-database" title="No documents yet" description="Upload a file or add a URL above. Your chatbot answers only from what you add here." compact />
      <div v-else class="qq-card overflow-x-auto">
        <DocumentTable :documents="store.documents" :busy-id="busyId" @retry="retry" @delete="remove" />
      </div>
    </section>
  </div>
</template>
