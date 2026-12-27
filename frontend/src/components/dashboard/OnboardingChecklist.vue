<script setup>
import { computed } from 'vue'
import { useOnboarding } from '@/composables/useOnboarding'

const props = defineProps({
  hasChatbot: { type: Boolean, default: false },
  hasDocument: { type: Boolean, default: false },
  firstChatbotId: { type: String, default: '' },
})
const emit = defineEmits(['create'])
const { flags, mark } = useOnboarding()

const steps = computed(() => {
  const base = props.firstChatbotId ? `/dashboard/chatbots/${props.firstChatbotId}` : null
  // Later steps only count while a chatbot exists (flags outlive a deleted chatbot).
  const hasBot = props.hasChatbot
  return [
    { id: 'create', label: 'Create a chatbot', hint: 'Name it and write its instructions.', done: props.hasChatbot, action: () => emit('create') },
    { id: 'upload', label: 'Upload a document', hint: 'PDF, DOCX, TXT, Markdown or a URL.', done: hasBot && (props.hasDocument || !!flags.value.upload), to: base && `${base}/knowledge` },
    { id: 'chat', label: 'Test it in the playground', hint: 'Ask a question and check the citations.', done: hasBot && !!flags.value.chat, to: base && `${base}/playground` },
    { id: 'key', label: 'Create an API key', hint: 'Call your chatbot from your own app.', done: hasBot && !!flags.value.key, to: base && `${base}/api` },
  ]
})
const doneCount = computed(() => steps.value.filter((s) => s.done).length)
const nextId = computed(() => steps.value.find((s) => !s.done)?.id)
</script>

<template>
  <section v-if="!flags.dismissed && doneCount < steps.length" class="qq-card mb-6 p-5" aria-labelledby="onboarding-title">
    <div class="flex items-start justify-between gap-4">
      <div>
        <h2 id="onboarding-title" class="text-sm font-semibold text-fg">Get started with QuickQ</h2>
        <p class="mt-0.5 text-xs text-muted">{{ doneCount }} of {{ steps.length }} steps complete</p>
      </div>
      <button type="button" class="text-xs text-muted hover:text-fg" @click="mark('dismissed')">Dismiss</button>
    </div>
    <div class="mt-3 h-1 overflow-hidden rounded-full bg-subtle" role="progressbar" :aria-valuenow="doneCount" aria-valuemin="0" :aria-valuemax="steps.length">
      <div class="h-full rounded-full bg-indigo-500 transition-all" :class="['w-0', 'w-1/4', 'w-1/2', 'w-3/4', 'w-full'][doneCount]" />
    </div>
    <ol class="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
      <li v-for="(s, i) in steps" :key="s.id">
        <component
          :is="s.done || (!s.to && !s.action) ? 'div' : s.to ? 'router-link' : 'button'"
          :to="s.to || undefined"
          :type="!s.to && s.action ? 'button' : undefined"
          class="flex h-full w-full items-start gap-3 rounded-md border p-3 text-left transition-colors"
          :class="s.id === nextId ? 'border-indigo-300 bg-accent-soft dark:border-indigo-500/40' : 'border-line hover:bg-subtle'"
          @click="!s.done && !s.to && s.action?.()"
        >
          <span
            class="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[10px] font-semibold"
            :class="s.done ? 'bg-emerald-500 text-white' : 'border border-line-strong text-muted'"
          >
            <i v-if="s.done" class="pi pi-check text-[9px]" aria-hidden="true" />
            <template v-else>{{ i + 1 }}</template>
          </span>
          <span>
            <span class="block text-sm font-medium" :class="s.done ? 'text-muted line-through' : 'text-fg'">{{ s.label }}</span>
            <span class="mt-0.5 block text-xs text-muted">{{ s.hint }}</span>
          </span>
          <span v-if="s.done" class="sr-only">(done)</span>
        </component>
      </li>
    </ol>
  </section>
</template>
