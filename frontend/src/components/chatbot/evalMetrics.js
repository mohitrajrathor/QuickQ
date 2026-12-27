export const RAGAS_METRICS = [
  { key: 'faithfulness', label: 'Faithfulness', help: 'Share of claims in the answer that are supported by the retrieved context. Low = hallucination.' },
  { key: 'answer_relevancy', label: 'Answer relevancy', help: 'How directly the answer addresses the question asked.' },
  { key: 'context_precision', label: 'Context precision', help: 'Whether the most relevant chunks are ranked at the top of retrieval.' },
  { key: 'context_recall', label: 'Context recall', help: 'Share of the ground-truth answer that is covered by the retrieved context.' },
]

export const avgKey = (key) => `average_${key}`

export function scoreTone(v) {
  if (v == null) return 'text-muted'
  if (v >= 0.8) return 'text-emerald-600 dark:text-emerald-400'
  if (v >= 0.6) return 'text-amber-600 dark:text-amber-400'
  return 'text-red-600 dark:text-red-400'
}

export const isDone = (s) => ['complete', 'completed'].includes(s)
export const isActive = (s) => ['pending', 'running'].includes(s)
