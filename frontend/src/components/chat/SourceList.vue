<script setup>
defineProps({
  sources: { type: Array, default: () => [] },
})
const emit = defineEmits(['open'])

function label(s) {
  const name = s.source || 'Document'
  return s.page != null ? `${name} · p.${s.page}` : name
}
</script>

<template>
  <div v-if="sources.length" class="mt-3 border-t border-line pt-2.5">
    <p class="mb-1.5 text-[11px] font-medium uppercase tracking-wide text-muted">Sources</p>
    <ul class="flex flex-wrap gap-1.5">
      <li v-for="(s, i) in sources" :key="s.id || i">
        <button
          type="button"
          class="inline-flex max-w-[240px] items-center gap-1.5 rounded-md border border-line bg-surface px-2 py-1 text-xs text-fg-2 transition-colors hover:border-indigo-300 hover:text-fg"
          :aria-label="`Open source ${i + 1}: ${label(s)}`"
          @click="emit('open', i)"
        >
          <span class="font-mono text-[10.5px] font-semibold text-accent-fg">{{ i + 1 }}</span>
          <span class="truncate">{{ label(s) }}</span>
        </button>
      </li>
    </ul>
  </div>
</template>
