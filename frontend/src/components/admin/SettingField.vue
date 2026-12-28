<script setup>
// One settings row: label + help on the left, control on the right.
// Emits `request-change` for every edit so the parent can confirm dangerous ones.
import { computed, ref } from 'vue'
import InputNumber from 'primevue/inputnumber'
import Select from 'primevue/select'
import SelectButton from 'primevue/selectbutton'
import Slider from 'primevue/slider'
import ToggleSwitch from 'primevue/toggleswitch'
import { GROQ_MODELS } from './settingsSchema'

const props = defineProps({
  field: { type: Object, required: true },
  value: { type: [String, Number, Boolean, null], default: null },
  error: { type: String, default: '' },
  dirty: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['request-change'])

const id = computed(() => `setting-${props.field.key}`)
const helpId = computed(() => `${id.value}-help`)
const errId = computed(() => `${id.value}-error`)
const describedBy = computed(() => [helpId.value, props.error ? errId.value : ''].filter(Boolean).join(' '))
// Controls are uncontrolled internally; bump `rev` to re-sync them with `value`
// when the parent rejects a change (e.g. a cancelled confirmation).
const rev = ref(0)
const revert = () => { rev.value += 1 }
const update = (v) => emit('request-change', props.field, v, revert)
</script>

<template>
  <div class="grid grid-cols-1 gap-3 py-4 md:grid-cols-[1fr_minmax(0,18rem)] md:items-center md:gap-8">
    <div class="min-w-0">
      <label :for="id" :id="`${id}-label`" class="flex items-center gap-2 text-sm font-medium text-fg">
        {{ field.label }}
        <span v-if="dirty" class="inline-flex items-center gap-1 rounded bg-accent-soft px-1.5 py-0.5 text-[0.7rem] font-medium text-accent-fg">
          <i class="pi pi-pencil text-[0.6rem]" aria-hidden="true" />Modified
        </span>
      </label>
      <p :id="helpId" class="mt-0.5 text-xs text-muted">{{ field.help }}</p>
    </div>

    <div :key="rev" class="flex flex-col gap-1 md:items-end">
      <ToggleSwitch
        v-if="field.type === 'toggle'"
        :input-id="id"
        :model-value="!!value"
        :disabled="disabled"
        :aria-describedby="describedBy"
        @update:model-value="update"
      />
      <Select
        v-else-if="field.type === 'model'"
        :input-id="id"
        :model-value="value"
        :options="field.options || GROQ_MODELS"
        option-label="label"
        option-value="value"
        editable
        size="small"
        class="w-full"
        :invalid="!!error"
        :disabled="disabled"
        :aria-describedby="describedBy"
        @update:model-value="update"
      />
      <SelectButton
        v-else-if="field.type === 'select'"
        :model-value="value"
        :options="field.options"
        option-label="label"
        option-value="value"
        :allow-empty="false"
        size="small"
        :invalid="!!error"
        :disabled="disabled"
        :aria-labelledby="`${id}-label`"
        :aria-describedby="describedBy"
        @update:model-value="update"
      />
      <InputNumber
        v-else-if="field.type === 'number'"
        :input-id="id"
        :model-value="value"
        :min="field.min"
        :max="field.max"
        :suffix="field.suffix ? ` ${field.suffix}` : ''"
        show-buttons
        :use-grouping="true"
        size="small"
        fluid
        :invalid="!!error"
        :disabled="disabled"
        :aria-describedby="describedBy"
        @update:model-value="update"
      />
      <div v-else-if="field.type === 'slider'" class="flex w-full items-center gap-4">
        <Slider
          :model-value="value"
          :min="field.min"
          :max="field.max"
          :step="field.step"
          class="flex-1"
          :disabled="disabled"
          :aria-labelledby="`${id}-label`"
          :aria-describedby="describedBy"
          @update:model-value="update"
        />
        <InputNumber
          :input-id="id"
          :model-value="value"
          :min="field.min"
          :max="field.max"
          :step="field.step"
          :min-fraction-digits="2"
          :max-fraction-digits="2"
          size="small"
          input-class="w-16 text-right"
          :invalid="!!error"
          :disabled="disabled"
          :aria-describedby="describedBy"
          @update:model-value="update"
        />
      </div>
      <p v-if="error" :id="errId" role="alert" class="flex items-center gap-1 text-xs text-red-700 dark:text-red-400">
        <i class="pi pi-exclamation-circle text-[0.7rem]" aria-hidden="true" />{{ error }}
      </p>
    </div>
  </div>
</template>
