<script setup>
import { ref } from 'vue'
import { useToast } from 'primevue/usetoast'
import ProgressBar from 'primevue/progressbar'
import UrlIngestForm from './UrlIngestForm.vue'
import { documentService } from '@/services/documents'
import { useChatbotStore } from '@/stores/chatbot'
import { useOnboarding } from '@/composables/useOnboarding'
import { getErrorMessage } from '@/utils/errors'
import { formatBytes } from '@/utils/format'
import { fileCache } from './fileCache'

const MAX_MB = Number(import.meta.env.VITE_MAX_UPLOAD_MB) || 10
const EXT = ['pdf', 'docx', 'txt', 'md']

const store = useChatbotStore()
const toast = useToast()
const { mark } = useOnboarding()
const dragging = ref(false)
const input = ref(null)
const queue = ref([])

function validate(file) {
  const ext = file.name.split('.').pop()?.toLowerCase()
  if (!EXT.includes(ext)) return `“${file.name}” is a .${ext} file. Upload PDF, DOCX, TXT or Markdown.`
  if (file.size > MAX_MB * 1024 * 1024) return `“${file.name}” is ${formatBytes(file.size)}. The limit is ${MAX_MB} MB.`
  if (file.size === 0) return `“${file.name}” is empty.`
  return ''
}

async function uploadOne(file) {
  const item = { id: `${file.name}-${Date.now()}`, name: file.name, progress: 0, error: '' }
  queue.value.push(item)
  const entry = queue.value[queue.value.length - 1]
  try {
    const doc = await documentService.upload(store.bot.id, file, { onProgress: (p) => (entry.progress = p) })
    fileCache.set(doc.id, file)
    store.upsertDocument(doc)
    mark('upload')
    queue.value = queue.value.filter((q) => q !== entry)
    return doc
  } catch (err) {
    entry.error = getErrorMessage(err, 'Upload failed.')
    return null
  }
}

async function handleFiles(fileList) {
  const files = Array.from(fileList || [])
  const valid = []
  for (const f of files) {
    const problem = validate(f)
    if (problem) toast.add({ severity: 'warn', summary: 'File skipped', detail: problem, life: 6000 })
    else valid.push(f)
  }
  let ok = 0
  for (const f of valid) if (await uploadOne(f)) ok++
  if (ok) toast.add({ severity: 'success', summary: `${ok} file${ok === 1 ? '' : 's'} uploaded`, detail: 'Indexing has started. Status updates automatically.', life: 4000 })
  if (input.value) input.value.value = ''
}

function onDrop(e) {
  dragging.value = false
  handleFiles(e.dataTransfer?.files)
}

defineExpose({ uploadOne })
</script>

<template>
  <div class="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
    <div
      class="flex flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-10 text-center transition-colors"
      :class="dragging ? 'border-indigo-500 bg-accent-soft' : 'border-line-strong bg-surface'"
      @dragover.prevent="dragging = true"
      @dragleave.prevent="dragging = false"
      @drop.prevent="onDrop"
    >
      <span class="mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-accent-soft text-accent-fg"><i class="pi pi-cloud-upload" aria-hidden="true" /></span>
      <p class="text-sm font-medium text-fg">Drag and drop files here</p>
      <p class="mt-1 text-xs text-muted">PDF, DOCX, TXT or Markdown · up to {{ MAX_MB }} MB each</p>
      <label class="mt-4 inline-flex cursor-pointer items-center gap-2 rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white transition-colors hover:bg-indigo-700 focus-within:ring-2 focus-within:ring-indigo-500 focus-within:ring-offset-2">
        <i class="pi pi-folder-open text-xs" aria-hidden="true" /> Browse files
        <input ref="input" type="file" class="sr-only" multiple accept=".pdf,.docx,.txt,.md" @change="handleFiles($event.target.files)" />
      </label>
    </div>
    <UrlIngestForm />
    <ul v-if="queue.length" class="space-y-2 lg:col-span-2" aria-live="polite">
      <li v-for="q in queue" :key="q.id" class="qq-card px-4 py-3">
        <div class="mb-1.5 flex items-center justify-between gap-3 text-sm">
          <span class="truncate text-fg-2">{{ q.name }}</span>
          <button v-if="q.error" type="button" class="text-xs text-muted hover:text-fg" @click="queue = queue.filter((x) => x !== q)">Dismiss</button>
          <span v-else class="text-xs tabular-nums text-muted">{{ q.progress }}%</span>
        </div>
        <p v-if="q.error" class="text-xs text-red-600 dark:text-red-400" role="alert">{{ q.error }}</p>
        <ProgressBar v-else :value="q.progress" :show-value="false" class="!h-1.5" :aria-label="`Uploading ${q.name}`" />
      </li>
    </ul>
  </div>
</template>
