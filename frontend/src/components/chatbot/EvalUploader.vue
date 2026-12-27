<script setup>
import { ref } from 'vue'
import { useToast } from 'primevue/usetoast'
import Button from 'primevue/button'
import { evalService } from '@/services/evals'
import { useChatbotStore } from '@/stores/chatbot'
import { getErrorMessage } from '@/utils/errors'

const emit = defineEmits(['started'])
const store = useChatbotStore()
const toast = useToast()
const file = ref(null)
const rows = ref(0)
const error = ref('')
const running = ref(false)
const input = ref(null)
const mode = ref('standard')

const SAMPLE = 'question,ground_truth\n"What file types can I upload?","PDF, DOCX and TXT files, plus URLs."\n'
const sampleHref = `data:text/csv;charset=utf-8,${encodeURIComponent(SAMPLE)}`

async function pick(e) {
  const f = e.target.files?.[0]
  error.value = ''
  file.value = null
  if (!f) return
  if (!f.name.toLowerCase().endsWith('.csv')) {
    error.value = 'Upload a .csv file.'
    return
  }
  const text = await f.text()
  const lines = text.split(/\r?\n/).filter((l) => l.trim())
  const header = (lines[0] || '').toLowerCase().replace(/"/g, '').split(',').map((h) => h.trim())
  if (!header.includes('question') || !header.some((h) => ['ground_truth', 'groundtruth', 'reference', 'target'].includes(h))) {
    error.value = 'The first row must contain "question" and "ground_truth" columns.'
    return
  }
  rows.value = Math.max(lines.length - 1, 0)
  file.value = f
}

async function start() {
  if (!file.value) return
  running.value = true
  try {
    const run = await evalService.create(store.bot.id, file.value, mode.value)
    toast.add({ severity: 'success', summary: 'Evaluation started', detail: 'Scores appear here when the run finishes.', life: 4000 })
    file.value = null
    if (input.value) input.value.value = ''
    emit('started', run)
  } catch (err) {
    toast.add({ severity: 'error', summary: 'Could not start evaluation', detail: getErrorMessage(err), life: 6000 })
  } finally {
    running.value = false
  }
}
</script>

<template>
  <section class="qq-card p-5" aria-labelledby="eval-upload-title">
    <h2 id="eval-upload-title" class="text-base font-semibold text-fg">Run an evaluation</h2>
    <p class="mt-1 text-sm text-muted">
      Upload a CSV of questions with expected answers. QuickQ answers each one and scores it with RAGAS.
      <a :href="sampleHref" download="quickq-eval-sample.csv" class="qq-link">Download a sample CSV</a>
    </p>
    <div class="mt-4 flex flex-wrap items-center gap-3">
      <label class="inline-flex cursor-pointer items-center gap-2 rounded-md border border-line-strong bg-surface px-3 py-1.5 text-sm font-medium text-fg-2 hover:bg-subtle focus-within:ring-2 focus-within:ring-indigo-500">
        <i class="pi pi-file text-xs" aria-hidden="true" /> {{ file ? file.name : 'Choose CSV' }}
        <input ref="input" type="file" accept=".csv,text/csv" class="sr-only" @change="pick" />
      </label>
      <label class="inline-flex items-center gap-2 text-sm text-fg-2">
        <span>Mode</span>
        <select v-model="mode" class="rounded-md border border-line-strong bg-surface px-2 py-1.5 text-sm text-fg focus:outline-none focus:ring-2 focus:ring-indigo-500" aria-label="RAG mode to evaluate">
          <option value="standard">Standard</option>
          <option value="agentic">Agentic</option>
        </select>
      </label>
      <span v-if="file" class="text-xs text-muted">{{ rows }} question{{ rows === 1 ? '' : 's' }} found</span>
      <Button label="Start evaluation" icon="pi pi-play" size="small" :disabled="!file || !store.readyDocs.length" :loading="running" @click="start" />
    </div>
    <p v-if="error" class="qq-error" role="alert">{{ error }}</p>
    <p v-else-if="store.docsLoaded && !store.readyDocs.length" class="qq-hint">Add at least one ready document before evaluating.</p>
  </section>
</template>
