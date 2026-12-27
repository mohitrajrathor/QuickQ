<script setup>
import { ref, computed } from 'vue'

const props = defineProps({
  steps: { type: Array, default: () => [] },
  running: { type: Boolean, default: false },
  mode: { type: String, default: 'agentic' },
})

const open = ref(false)

const ICONS = {
  plan: 'pi pi-sitemap',
  search: 'pi pi-search',
  rewrite: 'pi pi-pencil',
  reflect: 'pi pi-sync',
  answer: 'pi pi-comment',
}
const LABELS = { plan: 'Plan', search: 'Search', rewrite: 'Rewrite query', reflect: 'Reflect', answer: 'Answer' }

const summary = computed(() => {
  const n = props.steps.length
  if (props.running && n) return `${LABELS[props.steps[n - 1].type] || 'Working'}…`
  const kind = props.mode === 'agentic' ? 'agent' : 'retrieval'
  return `${n} ${kind} step${n === 1 ? '' : 's'}`
})

function detailText(detail) {
  if (detail == null) return ''
  return typeof detail === 'string' ? detail : JSON.stringify(detail)
}
</script>

<template>
  <div v-if="steps.length" class="mb-2">
    <button
      type="button"
      class="inline-flex items-center gap-1.5 rounded-md px-1.5 py-0.5 text-xs font-medium text-muted transition-colors hover:bg-subtle hover:text-fg"
      :aria-expanded="open"
      @click="open = !open"
    >
      <i v-if="running" class="pi pi-spin pi-spinner text-[10px]" aria-hidden="true" />
      <i v-else class="pi pi-bolt text-[10px] text-accent-fg" aria-hidden="true" />
      {{ summary }}
      <i :class="open ? 'pi pi-chevron-up' : 'pi pi-chevron-down'" class="text-[9px]" aria-hidden="true" />
    </button>
    <ol v-if="open" class="relative ml-2.5 mt-2 space-y-2.5 border-l border-line pl-4" :aria-label="mode === 'agentic' ? 'Agent steps' : 'Retrieval steps'">
      <li v-for="(step, i) in steps" :key="i" class="relative">
        <span
          class="absolute -left-[25px] top-0 flex h-[17px] w-[17px] items-center justify-center rounded-full border border-line bg-surface text-muted"
          aria-hidden="true"
        >
          <i :class="ICONS[step.type] || 'pi pi-circle'" class="text-[8px]" />
        </span>
        <p class="text-xs font-medium text-fg">{{ LABELS[step.type] || step.type }}</p>
        <p v-if="step.detail" class="mt-0.5 whitespace-pre-wrap break-words text-xs text-muted">{{ detailText(step.detail) }}</p>
      </li>
    </ol>
  </div>
</template>
