<script setup>
const model = defineModel({ type: String, default: 'public' })

const OPTIONS = [
  { value: 'public', icon: 'pi pi-globe', title: 'Public', text: 'Anyone with the link or widget can chat.' },
  { value: 'restricted', icon: 'pi pi-lock', title: 'Restricted', text: 'Only signed-in users on your email allow list.' },
]
</script>

<template>
  <div role="radiogroup" aria-label="Access type" class="grid gap-2 sm:grid-cols-2">
    <button
      v-for="o in OPTIONS"
      :key="o.value"
      type="button"
      role="radio"
      :aria-checked="model === o.value"
      class="flex items-start gap-3 rounded-md border p-3 text-left transition-colors"
      :class="model === o.value ? 'border-indigo-500 bg-accent-soft ring-1 ring-indigo-500' : 'border-line hover:bg-subtle'"
      @click="model = o.value"
    >
      <i :class="o.icon" class="mt-0.5 text-sm" aria-hidden="true" />
      <span>
        <span class="block text-sm font-medium text-fg">{{ o.title }}</span>
        <span class="mt-0.5 block text-xs text-muted">{{ o.text }}</span>
      </span>
    </button>
  </div>
</template>
