<script setup>
import { ref } from 'vue'
import { validateEmail } from '@/utils/validation'

const emails = defineModel({ type: Array, default: () => [] })
const draft = ref('')
const error = ref('')

function add() {
  const parts = draft.value.split(/[\s,;]+/).map((s) => s.trim().toLowerCase()).filter(Boolean)
  if (!parts.length) return
  const bad = parts.find((p) => validateEmail(p))
  if (bad) {
    error.value = `“${bad}” is not a valid email address.`
    return
  }
  emails.value = [...new Set([...emails.value, ...parts])]
  draft.value = ''
  error.value = ''
}

function removeAt(i) {
  emails.value = emails.value.filter((_, idx) => idx !== i)
}

function onKeydown(e) {
  if (['Enter', ',', 'Tab'].includes(e.key) && draft.value.trim()) {
    e.preventDefault()
    add()
  } else if (e.key === 'Backspace' && !draft.value && emails.value.length) {
    removeAt(emails.value.length - 1)
  }
}
</script>

<template>
  <div>
    <div
      class="flex min-h-[42px] flex-wrap items-center gap-1.5 rounded-md border bg-surface px-2 py-1.5 focus-within:border-indigo-500 focus-within:ring-2 focus-within:ring-indigo-500/30"
      :class="error ? 'border-red-400' : 'border-line-strong'"
    >
      <span v-for="(e, i) in emails" :key="e" class="inline-flex items-center gap-1 rounded bg-subtle py-0.5 pl-2 pr-1 text-xs text-fg-2">
        {{ e }}
        <button type="button" class="inline-flex h-4 w-4 items-center justify-center rounded text-muted hover:bg-line hover:text-fg" :aria-label="`Remove ${e}`" @click="removeAt(i)">
          <i class="pi pi-times text-[8px]" aria-hidden="true" />
        </button>
      </span>
      <input
        id="allowed-emails"
        v-model="draft"
        type="email"
        class="min-w-[180px] flex-1 bg-transparent py-0.5 text-sm text-fg outline-none placeholder:text-muted"
        placeholder="name@company.com, press Enter"
        aria-describedby="allowed-emails-msg"
        @keydown="onKeydown"
        @blur="add"
      />
    </div>
    <p v-if="error" id="allowed-emails-msg" class="qq-error" role="alert">{{ error }}</p>
    <p v-else id="allowed-emails-msg" class="qq-hint">{{ emails.length }} allowed. Paste several separated by commas.</p>
  </div>
</template>
