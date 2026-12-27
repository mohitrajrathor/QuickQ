<script setup>
import { ref, computed, nextTick } from 'vue'

const props = defineProps({
  busy: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  placeholder: { type: String, default: 'Ask a question…' },
  maxLength: { type: Number, default: 4000 },
})
const emit = defineEmits(['send', 'stop'])

const text = ref('')
const el = ref(null)
const remaining = computed(() => props.maxLength - text.value.length)
const canSend = computed(() => !props.disabled && !props.busy && text.value.trim().length > 0 && remaining.value >= 0)

function autosize() {
  const t = el.value
  if (!t) return
  t.style.height = 'auto'
  t.style.height = `${Math.min(t.scrollHeight, 160)}px`
}

function submit() {
  if (!canSend.value) return
  emit('send', text.value)
  text.value = ''
  nextTick(autosize)
}

function onKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    submit()
  } else if (e.key === 'Escape' && props.busy) {
    emit('stop')
  }
}

function focus() {
  el.value?.focus()
}

function fill(value) {
  text.value = value
  nextTick(() => {
    autosize()
    focus()
  })
}

defineExpose({ focus, fill })
</script>

<template>
  <form @submit.prevent="submit">
    <label for="qq-composer" class="sr-only">Message</label>
    <div class="relative">
    <textarea
      id="qq-composer"
      ref="el"
      v-model="text"
      rows="1"
      :maxlength="maxLength"
      :disabled="disabled"
      :placeholder="placeholder"
      class="block max-h-40 w-full resize-none rounded-lg border border-line bg-surface py-2.5 pl-3.5 pr-12 text-sm text-fg placeholder:text-muted focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 disabled:cursor-not-allowed disabled:opacity-60"
      @input="autosize"
      @keydown="onKeydown"
    />
    <button
      v-if="busy"
      type="button"
      class="absolute bottom-1.5 right-1.5 inline-flex h-8 w-8 items-center justify-center rounded-md bg-fg text-app transition-opacity hover:opacity-85"
      aria-label="Stop generating (Esc)"
      v-tooltip.top="'Stop (Esc)'"
      @click="emit('stop')"
    >
      <i class="pi pi-stop text-xs" aria-hidden="true" />
    </button>
    <button
      v-else
      type="submit"
      :disabled="!canSend"
      class="absolute bottom-1.5 right-1.5 inline-flex h-8 w-8 items-center justify-center rounded-md bg-indigo-600 text-white transition-colors hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-line-strong disabled:text-muted"
      aria-label="Send message (Enter)"
    >
      <i class="pi pi-arrow-up text-xs" aria-hidden="true" />
    </button>
    </div>
    <div class="mt-1.5 flex items-center justify-between px-0.5 text-[11px] text-muted">
      <span class="hidden sm:inline"><kbd class="qq-kbd">Enter</kbd> to send · <kbd class="qq-kbd">Shift</kbd>+<kbd class="qq-kbd">Enter</kbd> new line</span>
      <span :class="remaining < 200 ? 'text-amber-600 dark:text-amber-400' : ''" aria-live="polite">
        <template v-if="remaining < 500">{{ remaining }} characters left</template>
      </span>
    </div>
  </form>
</template>
