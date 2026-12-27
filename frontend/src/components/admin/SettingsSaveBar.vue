<script setup>
import Button from 'primevue/button'

defineProps({
  count: { type: Number, default: 0 },
  invalid: { type: Boolean, default: false },
  saving: { type: Boolean, default: false },
})
defineEmits(['save', 'reset'])
</script>

<template>
  <Transition
    enter-active-class="transition duration-150 ease-out"
    enter-from-class="translate-y-4 opacity-0"
    leave-active-class="transition duration-100 ease-in"
    leave-to-class="translate-y-4 opacity-0"
  >
    <div v-if="count" class="sticky bottom-4 z-10 mt-6" role="region" aria-label="Unsaved changes">
      <div class="flex flex-col gap-3 rounded-lg border border-line bg-surface px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
        <p class="flex items-center gap-2 text-sm text-fg-2" aria-live="polite">
          <i :class="invalid ? 'pi pi-exclamation-circle text-red-600 dark:text-red-400' : 'pi pi-info-circle text-indigo-500'" aria-hidden="true" />
          <span v-if="invalid">Fix the highlighted fields before saving.</span>
          <span v-else>{{ count }} unsaved {{ count === 1 ? 'change' : 'changes' }}</span>
          <kbd class="hidden rounded border border-line bg-app px-1.5 text-xs text-muted sm:inline">Ctrl S</kbd>
        </p>
        <div class="flex gap-2">
          <Button label="Discard" icon="pi pi-undo" size="small" severity="secondary" outlined :disabled="saving" @click="$emit('reset')" />
          <Button label="Save changes" icon="pi pi-check" size="small" :loading="saving" :disabled="invalid" @click="$emit('save')" />
        </div>
      </div>
    </div>
  </Transition>
</template>
