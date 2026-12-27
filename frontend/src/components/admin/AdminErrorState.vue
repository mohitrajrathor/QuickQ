<script setup>
import Button from 'primevue/button'

defineProps({
  title: { type: String, default: 'Could not load data' },
  message: { type: String, default: '' },
  retrying: { type: Boolean, default: false },
})
defineEmits(['retry'])
</script>

<template>
  <div
    role="alert"
    class="flex flex-col items-center justify-center gap-3 rounded-lg border border-red-200 bg-red-50 dark:border-red-500/30 dark:bg-red-500/10 px-6 py-10 text-center"
  >
    <i class="pi pi-exclamation-triangle text-xl text-red-600 dark:text-red-400" aria-hidden="true" />
    <div>
      <p class="text-sm font-medium text-red-800 dark:text-red-300">{{ title }}</p>
      <p v-if="message" class="mt-1 text-sm text-red-700 dark:text-red-400">{{ message }}</p>
    </div>
    <Button
      label="Try again"
      icon="pi pi-refresh"
      size="small"
      severity="danger"
      outlined
      :loading="retrying"
      @click="$emit('retry')"
    />
  </div>
</template>
