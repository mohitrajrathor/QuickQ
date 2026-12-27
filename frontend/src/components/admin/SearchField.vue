<script setup>
import IconField from 'primevue/iconfield'
import InputIcon from 'primevue/inputicon'
import InputText from 'primevue/inputtext'

const model = defineModel({ type: String, default: '' })
defineProps({
  placeholder: { type: String, default: 'Search…' },
  label: { type: String, default: 'Search' },
})
</script>

<template>
  <IconField class="w-full sm:w-72">
    <InputIcon class="pi pi-search" />
    <InputText
      v-model.trim="model"
      type="search"
      size="small"
      class="w-full"
      :placeholder="placeholder"
      :aria-label="label"
      @keydown.esc="model = ''"
    />
  </IconField>
</template>
