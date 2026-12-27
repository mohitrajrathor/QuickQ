<script setup>
defineProps({
  eyebrow: { type: String, default: '' },
  title: { type: String, required: true },
  description: { type: String, default: '' },
})
</script>

<template>
  <div class="mx-auto mb-12 max-w-2xl text-center">
    <p v-if="eyebrow" class="text-xs font-semibold uppercase tracking-widest text-accent-fg">{{ eyebrow }}</p>
    <h2 class="mt-2 text-3xl font-semibold tracking-tight text-fg">{{ title }}</h2>
    <p v-if="description" class="mt-3 text-base text-muted">{{ description }}</p>
  </div>
</template>
