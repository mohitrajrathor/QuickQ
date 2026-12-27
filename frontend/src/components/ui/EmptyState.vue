<script setup>
defineProps({
  icon: { type: String, default: 'pi pi-inbox' },
  title: { type: String, required: true },
  description: { type: String, default: '' },
  compact: { type: Boolean, default: false },
})
</script>

<template>
  <div
    class="flex flex-col items-center justify-center rounded-lg border border-dashed border-line-strong text-center"
    :class="compact ? 'px-4 py-8' : 'px-6 py-14'"
  >
    <div class="mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-accent-soft text-accent-fg">
      <i :class="icon" class="text-base" aria-hidden="true" />
    </div>
    <h3 class="text-sm font-semibold text-fg">{{ title }}</h3>
    <p v-if="description" class="mt-1 max-w-sm text-sm text-muted">{{ description }}</p>
    <div v-if="$slots.default" class="mt-4 flex flex-wrap items-center justify-center gap-2">
      <slot />
    </div>
  </div>
</template>
