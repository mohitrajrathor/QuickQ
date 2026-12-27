<script setup>
defineProps({
  label: { type: String, required: true },
  value: { type: [String, Number], default: '—' },
  hint: { type: String, default: '' },
  icon: { type: String, default: '' },
  loading: { type: Boolean, default: false },
})
</script>

<template>
  <div class="qq-card p-4">
    <div class="flex items-center justify-between">
      <p class="text-xs font-medium text-muted">{{ label }}</p>
      <i v-if="icon" :class="icon" class="text-sm text-muted" aria-hidden="true" />
    </div>
    <div v-if="loading" class="mt-2 h-7 w-16 animate-pulse rounded bg-subtle" />
    <p v-else class="mt-1.5 text-2xl font-semibold tabular-nums tracking-tight text-fg">{{ value }}</p>
    <p v-if="hint" class="mt-1 text-xs text-muted">{{ hint }}</p>
  </div>
</template>
