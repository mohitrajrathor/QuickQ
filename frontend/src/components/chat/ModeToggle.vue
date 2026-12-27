<script setup>
const mode = defineModel({ type: String, default: 'standard' })
defineProps({ disabled: { type: Boolean, default: false } })

const OPTIONS = [
  { value: 'standard', label: 'Standard', hint: 'Single retrieval pass. Fastest answers.' },
  { value: 'agentic', label: 'Agentic', hint: 'Plans, rewrites and re-searches before answering. Slower, more thorough.' },
]
</script>

<template>
  <div role="radiogroup" aria-label="Answer mode" class="inline-flex rounded-md border border-line bg-subtle p-0.5">
    <button
      v-for="o in OPTIONS"
      :key="o.value"
      type="button"
      role="radio"
      :aria-checked="mode === o.value"
      :disabled="disabled"
      v-tooltip.bottom="o.hint"
      class="inline-flex items-center gap-1 rounded px-2.5 py-1 text-xs font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-60"
      :class="mode === o.value ? 'bg-surface text-fg shadow-sm ring-1 ring-line' : 'text-muted hover:text-fg'"
      @click="mode = o.value"
    >
      <i v-if="o.value === 'agentic'" class="pi pi-bolt text-[10px]" aria-hidden="true" />
      {{ o.label }}
    </button>
  </div>
</template>
