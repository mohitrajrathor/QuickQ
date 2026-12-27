<script setup>
// Latest RAGAS evaluation scores (0..1, higher is better).
import { computed } from 'vue'
import ProgressBar from 'primevue/progressbar'
import Skeleton from 'primevue/skeleton'
import AdminCard from './AdminCard.vue'
import AdminEmptyState from './AdminEmptyState.vue'
import { formatDateTime, formatScore } from './format'

const props = defineProps({
  evaluation: { type: Object, default: null },
  loading: { type: Boolean, default: false },
})

const METRICS = [
  { key: 'faithfulness', label: 'Faithfulness', help: 'Answer claims supported by retrieved context' },
  { key: 'answer_relevancy', label: 'Answer relevancy', help: 'How well the answer addresses the question' },
  { key: 'context_precision', label: 'Context precision', help: 'Relevant chunks ranked above irrelevant ones' },
  { key: 'context_recall', label: 'Context recall', help: 'Ground-truth facts covered by retrieved context' },
]

const rows = computed(() =>
  METRICS.map((m) => {
    const v = props.evaluation?.[m.key]
    return { ...m, value: v, pct: typeof v === 'number' ? Math.round(v * 100) : 0 }
  }),
)
const subtitle = computed(() =>
  props.evaluation
    ? `${props.evaluation.chatbot_name || 'Chatbot'} · ${formatDateTime(props.evaluation.created_at)}`
    : 'RAGAS metrics, 0 to 1 (higher is better)',
)
</script>

<template>
  <AdminCard title="Latest RAG evaluation" :subtitle="subtitle">
    <div v-if="loading" class="space-y-4">
      <Skeleton v-for="n in 4" :key="n" height="2rem" />
    </div>
    <AdminEmptyState
      v-else-if="!evaluation"
      icon="pi pi-verified"
      title="No evaluation runs yet"
      message="Run the RAGAS evaluation suite against a chatbot to see quality scores here."
    />
    <dl v-else class="space-y-3.5">
      <div v-for="row in rows" :key="row.key" :title="row.help">
        <div class="mb-1 flex items-center justify-between text-sm">
          <dt class="text-fg-2">{{ row.label }}</dt>
          <dd class="font-medium tabular-nums text-fg">{{ formatScore(row.value) }}</dd>
        </div>
        <ProgressBar :value="row.pct" :show-value="false" class="h-1.5!" :aria-label="`${row.label} ${formatScore(row.value)}`" />
      </div>
    </dl>
  </AdminCard>
</template>
