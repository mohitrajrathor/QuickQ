<script setup>
import SettingField from './SettingField.vue'

defineProps({
  section: { type: Object, required: true },
  form: { type: Object, required: true },
  errors: { type: Object, default: () => ({}) },
  dirtyKeys: { type: Object, default: () => new Set() },
  disabled: { type: Boolean, default: false },
})
defineEmits(['request-change'])
</script>

<template>
  <section :id="`section-${section.id}`" class="scroll-mt-6 rounded-lg border border-line bg-surface" :aria-labelledby="`section-${section.id}-title`">
    <header class="flex items-start gap-3 border-b border-line px-5 py-4">
      <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-accent-soft text-accent-fg" aria-hidden="true">
        <i :class="[section.icon, 'text-sm']" />
      </span>
      <div>
        <h2 :id="`section-${section.id}-title`" class="text-base font-semibold text-fg">{{ section.title }}</h2>
        <p class="text-xs text-muted">{{ section.description }}</p>
      </div>
    </header>
    <div class="divide-y divide-line px-5">
      <SettingField
        v-for="field in section.fields"
        :key="field.key"
        :field="field"
        :value="form[field.key]"
        :error="errors[field.key] || ''"
        :dirty="dirtyKeys.has(field.key)"
        :disabled="disabled"
        @request-change="(f, v, revert) => $emit('request-change', f, v, revert)"
      />
    </div>
  </section>
</template>
