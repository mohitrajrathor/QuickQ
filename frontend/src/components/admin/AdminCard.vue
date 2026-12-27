<script setup>
// Flat bordered card (no shadow) with optional header + actions slot.
defineProps({
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  bodyClass: { type: String, default: 'p-5' },
})
</script>

<template>
  <section class="rounded-lg border border-line bg-surface" :aria-label="title || undefined">
    <div
      v-if="title || $slots.actions"
      class="flex items-start justify-between gap-3 border-b border-line px-5 py-3.5"
    >
      <div class="min-w-0">
        <h2 class="text-sm font-semibold text-fg">{{ title }}</h2>
        <p v-if="subtitle" class="mt-0.5 text-xs text-muted">{{ subtitle }}</p>
      </div>
      <div v-if="$slots.actions" class="flex shrink-0 items-center gap-2">
        <slot name="actions" />
      </div>
    </div>
    <div :class="bodyClass">
      <slot />
    </div>
  </section>
</template>
