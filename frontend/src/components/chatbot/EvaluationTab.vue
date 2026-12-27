<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import Button from 'primevue/button'
import EmptyState from '@/components/ui/EmptyState.vue'
import EvalUploader from './EvalUploader.vue'
import EvalScoreCards from './EvalScoreCards.vue'
import EvalHistory from './EvalHistory.vue'
import EvalResults from './EvalResults.vue'
import { evalService } from '@/services/evals'
import { useChatbotStore } from '@/stores/chatbot'
import { getErrorMessage } from '@/utils/errors'
import { isDone, isActive } from './evalMetrics'

const POLL_MS = 4000
const store = useChatbotStore()
const details = ref({})
const selectedId = ref('')
const loadError = ref('')
let timer = null

const latestDone = computed(() => store.evalRuns.find((r) => isDone(r.status)))
const selected = computed(() => details.value[selectedId.value || latestDone.value?.id] || null)
const activeRuns = computed(() => store.evalRuns.filter((r) => isActive(r.status)))

async function loadDetail(id) {
  try {
    details.value = { ...details.value, [id]: await evalService.get(store.bot.id, id) }
  } catch {
    /* keep table usable without scores */
  }
}

async function refresh() {
  loadError.value = ''
  try {
    await store.loadEvals()
    const missing = store.evalRuns.filter((r) => isDone(r.status) && !details.value[r.id]).slice(0, 10)
    await Promise.all(missing.map((r) => loadDetail(r.id)))
  } catch (err) {
    loadError.value = getErrorMessage(err, 'Could not load evaluations.')
  }
  schedule()
}

function schedule() {
  clearTimeout(timer)
  if (activeRuns.value.length) timer = setTimeout(refresh, POLL_MS)
}

async function resume(runId) {
  loadError.value = ''
  try {
    const run = await evalService.resume(store.bot.id, runId)
    const idx = store.evalRuns.findIndex((r) => r.id === runId)
    if (idx !== -1) store.evalRuns[idx] = { ...store.evalRuns[idx], ...run }
    schedule()
  } catch (err) {
    loadError.value = getErrorMessage(err, 'Could not resume the evaluation.')
  }
}

function onStarted(run) {
  store.addEvalRun(run)
  schedule()
}

onMounted(() => {
  refresh()
  if (!store.docsLoaded) store.loadDocuments().catch(() => {})
})
onBeforeUnmount(() => clearTimeout(timer))
</script>

<template>
  <div class="space-y-8">
    <EvalUploader @started="onStarted" />

    <div v-if="activeRuns.length" class="flex items-center gap-2 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200" role="status">
      <i class="pi pi-spin pi-spinner text-xs" aria-hidden="true" />
      {{ activeRuns.length }} evaluation{{ activeRuns.length === 1 ? '' : 's' }} running. This page refreshes automatically; you can leave and come back.
    </div>

    <EvalScoreCards :run="selected" />

    <section aria-labelledby="history-title">
      <div class="mb-3 flex items-center justify-between">
        <h2 id="history-title" class="text-base font-semibold text-fg">History</h2>
        <Button label="Refresh" icon="pi pi-refresh" text size="small" severity="secondary" @click="refresh" />
      </div>
      <EmptyState v-if="loadError" icon="pi pi-exclamation-triangle" title="Couldn't load evaluations" :description="loadError" compact>
        <Button label="Try again" size="small" severity="secondary" outlined @click="refresh" />
      </EmptyState>
      <div v-else-if="!store.evalsLoaded" class="qq-card h-24 animate-pulse" aria-busy="true" />
      <EmptyState v-else-if="!store.evalRuns.length" icon="pi pi-chart-bar" title="No evaluations yet" description="Run your first evaluation above to get baseline RAGAS scores." compact />
      <EvalHistory v-else :runs="store.evalRuns" :details="details" :selected-id="selected?.id || ''" @select="(id) => (selectedId = id)" @resume="resume" />
    </section>

    <EvalResults v-if="selected?.results?.length" :run="selected" />
  </div>
</template>
