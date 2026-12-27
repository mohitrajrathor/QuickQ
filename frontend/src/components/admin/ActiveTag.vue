<script setup>
import Tag from 'primevue/tag'

defineProps({
  active: { type: Boolean, default: false },
  activeLabel: { type: String, default: 'Active' },
  inactiveLabel: { type: String, default: 'Inactive' },
})
</script>

<template>
  <Tag
    :severity="active ? 'success' : 'secondary'"
    :icon="active ? 'pi pi-check-circle' : 'pi pi-ban'"
    :value="active ? activeLabel : inactiveLabel"
  />
</template>
