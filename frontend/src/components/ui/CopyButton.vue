<script setup>
import { ref } from 'vue'
import { useToast } from 'primevue/usetoast'

const props = defineProps({
  text: { type: String, required: true },
  label: { type: String, default: 'Copy' },
  showLabel: { type: Boolean, default: false },
  successMessage: { type: String, default: 'Copied to clipboard' },
})

const toast = useToast()
const copied = ref(false)

async function copy() {
  try {
    await navigator.clipboard.writeText(props.text)
    copied.value = true
    toast.add({ severity: 'success', summary: props.successMessage, life: 2000 })
    setTimeout(() => (copied.value = false), 1800)
  } catch {
    toast.add({ severity: 'warn', summary: 'Copy failed', detail: 'Select the text and copy it manually.', life: 4000 })
  }
}
</script>

<template>
  <button
    type="button"
    class="inline-flex h-7 items-center gap-1.5 rounded-md px-2 text-xs font-medium text-muted transition-colors hover:bg-subtle hover:text-fg"
    :aria-label="copied ? 'Copied' : label"
    v-tooltip.top="showLabel ? null : label"
    @click="copy"
  >
    <i :class="copied ? 'pi pi-check text-emerald-500' : 'pi pi-copy'" class="text-xs" aria-hidden="true" />
    <span v-if="showLabel">{{ copied ? 'Copied' : label }}</span>
  </button>
</template>
