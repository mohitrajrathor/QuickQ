<script setup>
defineProps({
  icon: { type: String, default: 'pi pi-inbox' },
  title: { type: String, required: true },
  message: { type: String, default: '' },
})
</script>

<template>
  <div class="flex flex-col items-center justify-center gap-2 px-6 py-10 text-center">
    <span class="flex h-10 w-10 items-center justify-center rounded-full bg-subtle">
      <i :class="[icon, 'text-muted']" aria-hidden="true" />
    </span>
    <p class="text-sm font-medium text-fg">{{ title }}</p>
    <p v-if="message" class="max-w-sm text-sm text-muted">{{ message }}</p>
    <slot />
  </div>
</template>
