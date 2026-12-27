<script setup>
import { computed } from 'vue'
import Dialog from 'primevue/dialog'

const props = defineProps({
  source: { type: Object, default: null },
  index: { type: Number, default: 0 },
})
const visible = defineModel('visible', { type: Boolean, default: false })

const title = computed(() => {
  if (!props.source) return 'Source'
  const name = props.source.source || 'Document'
  return `[${props.index + 1}] ${name}${props.source.page != null ? ` · page ${props.source.page}` : ''}`
})
</script>

<template>
  <Dialog v-model:visible="visible" modal :header="title" class="w-[36rem] max-w-[95vw]" dismissable-mask>
    <div v-if="source" class="space-y-3">
      <p v-if="source.score != null" class="text-xs text-muted">
        Relevance score <span class="font-mono font-medium text-fg">{{ Number(source.score).toFixed(3) }}</span>
      </p>
      <blockquote class="max-h-[50vh] overflow-y-auto whitespace-pre-wrap rounded-md border border-line bg-subtle p-3 text-sm leading-relaxed text-fg-2">{{ source.content || 'No preview available for this source.' }}</blockquote>
    </div>
  </Dialog>
</template>
