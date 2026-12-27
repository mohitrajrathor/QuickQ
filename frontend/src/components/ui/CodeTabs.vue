<script setup>
import { ref, computed } from 'vue'
import CopyButton from './CopyButton.vue'

const props = defineProps({
  /** [{ id, label, code }] */
  snippets: { type: Array, required: true },
})

const active = ref(props.snippets[0]?.id)
const current = computed(() => props.snippets.find((s) => s.id === active.value) || props.snippets[0])
</script>

<template>
  <div class="overflow-hidden rounded-lg border border-line bg-slate-950 text-slate-100">
    <div class="flex items-center justify-between border-b border-white/10 px-2">
      <div role="tablist" aria-label="Code language" class="flex">
        <button
          v-for="s in snippets"
          :key="s.id"
          role="tab"
          type="button"
          :aria-selected="active === s.id"
          class="border-b-2 px-3 py-2 text-xs font-medium transition-colors"
          :class="active === s.id ? 'border-indigo-400 text-white' : 'border-transparent text-slate-400 hover:text-slate-200'"
          @click="active = s.id"
        >
          {{ s.label }}
        </button>
      </div>
      <CopyButton :text="current.code" label="Copy code" class="!text-slate-400 hover:!bg-white/10 hover:!text-white" />
    </div>
    <pre class="overflow-x-auto p-4 font-mono text-[12.5px] leading-relaxed"><code>{{ current.code }}</code></pre>
  </div>
</template>
