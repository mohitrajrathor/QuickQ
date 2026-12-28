<script setup>
import { computed } from 'vue'
import { renderMarkdown } from '@/utils/markdown'
import { formatMs } from '@/utils/format'
import AgentSteps from './AgentSteps.vue'
import SourceList from './SourceList.vue'
import CopyButton from '@/components/ui/CopyButton.vue'

const props = defineProps({
  message: { type: Object, required: true },
  isLast: { type: Boolean, default: false },
  showMeta: { type: Boolean, default: false },
})
const emit = defineEmits(['cite', 'retry'])

const m = computed(() => props.message)
const streaming = computed(() => m.value.status === 'streaming')
const html = computed(() => renderMarkdown(m.value.content, m.value.sources?.length || 0))
const isProblem = computed(() => ['error', 'rate_limited'].includes(m.value.status))

function onClick(e) {
  const btn = e.target.closest?.('[data-cite]')
  if (btn) emit('cite', Number(btn.dataset.cite) - 1)
}
</script>

<template>
  <div v-if="m.role === 'user'" class="flex justify-end">
    <div class="max-w-[85%] whitespace-pre-wrap break-words rounded-xl rounded-br-sm bg-indigo-600 px-3.5 py-2 text-sm text-white">
      {{ m.content }}
    </div>
  </div>

  <div v-else class="group flex gap-2.5">
    <div class="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-accent-soft text-accent-fg" aria-hidden="true">
      <i class="pi pi-sparkles text-xs" />
    </div>
    <div class="min-w-0 max-w-[90%] flex-1">
      <AgentSteps :steps="m.steps" :running="streaming" :mode="m.mode" />

      <div
        v-if="isProblem"
        role="alert"
        class="rounded-xl rounded-tl-sm border px-3.5 py-2.5 text-sm"
        :class="m.status === 'rate_limited'
          ? 'border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200'
          : 'border-red-200 bg-red-50 text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-200'"
      >
        <i :class="m.status === 'rate_limited' ? 'pi pi-clock' : 'pi pi-exclamation-circle'" class="mr-1.5 text-xs" aria-hidden="true" />
        {{ m.error }}
      </div>

      <div
        v-else
        class="rounded-xl rounded-tl-sm px-3.5 py-2.5"
        :class="m.blocked ? 'border border-amber-200 bg-amber-50 dark:border-amber-500/30 dark:bg-amber-500/10' : 'bg-subtle'"
      >
        <p v-if="m.blocked" class="mb-1 flex items-center gap-1.5 text-xs font-semibold text-amber-800 dark:text-amber-300">
          <i class="pi pi-shield text-xs" aria-hidden="true" /> Blocked by safety guardrails
        </p>
        <div v-if="streaming && !m.content" class="flex items-center gap-1 py-1.5" aria-label="Assistant is thinking">
          <span class="h-1.5 w-1.5 animate-bounce rounded-full bg-muted" />
          <span class="h-1.5 w-1.5 animate-bounce rounded-full bg-muted [animation-delay:150ms]" />
          <span class="h-1.5 w-1.5 animate-bounce rounded-full bg-muted [animation-delay:300ms]" />
          <span v-if="m.slowWait" role="status" class="ml-2 text-xs text-muted">Primary models are busy - using a slower backup model...</span>
        </div>
        <!-- eslint-disable-next-line vue/no-v-html -- sanitized with DOMPurify -->
        <div v-else class="qq-prose" :class="{ 'qq-caret': streaming }" v-html="html" @click="onClick" />
        <p v-if="m.status === 'stopped'" class="mt-1.5 text-xs italic text-muted">Generation stopped.</p>
        <SourceList v-if="!m.blocked" :sources="m.sources" @open="(i) => emit('cite', i)" />
      </div>

      <div v-if="!streaming && m.status !== 'welcome'" class="mt-1 flex h-7 items-center gap-1 text-xs text-muted">
        <CopyButton v-if="m.content && !isProblem" :text="m.content" label="Copy answer" />
        <span
          v-if="m.provider === 'nim' && !m.blocked"
          class="rounded bg-subtle px-1.5 py-0.5 text-[0.7rem] font-medium text-muted"
          v-tooltip.top="'Groq was busy, so a slower NVIDIA NIM backup model answered'"
        >slow fallback</span>
        <button
          v-if="isLast && !m.blocked"
          type="button"
          class="inline-flex h-7 items-center gap-1.5 rounded-md px-2 font-medium transition-colors hover:bg-subtle hover:text-fg"
          aria-label="Regenerate answer"
          v-tooltip.top="'Regenerate'"
          @click="emit('retry')"
        >
          <i class="pi pi-refresh text-xs" aria-hidden="true" />
        </button>
        <span v-if="showMeta && m.latency_ms != null && !m.blocked" class="ml-1 flex items-center gap-2 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100">
          <span>{{ formatMs(m.latency_ms) }}</span>
          <span v-if="m.model" class="font-mono">{{ m.model }}</span>
          <span v-if="m.fallback_used" class="rounded bg-amber-100 px-1.5 py-0.5 font-medium text-amber-800 dark:bg-amber-500/15 dark:text-amber-300">fallback</span>
          <span v-if="m.mode" class="capitalize">{{ m.mode }}</span>
        </span>
      </div>
    </div>
  </div>
</template>
