<script setup>
import { ref, computed, watch, nextTick, onMounted } from 'vue'
import { getChatInfo } from '@/services/chat'
import { useChat } from '@/composables/useChat'
import { getErrorMessage } from '@/utils/errors'
import ChatMessage from './ChatMessage.vue'
import ChatComposer from './ChatComposer.vue'
import ModeToggle from './ModeToggle.vue'
import SourceDialog from './SourceDialog.vue'
import ChatUnavailable from './ChatUnavailable.vue'

const props = defineProps({
  chatbotId: { type: String, required: true },
  /** Used when the public /info endpoint is unavailable (e.g. owner playground). */
  fallbackInfo: { type: Object, default: null },
  suggestions: { type: Array, default: () => [] },
  showMeta: { type: Boolean, default: false },
  showHeader: { type: Boolean, default: true },
  /** Height of the message area. Give a fixed height plus flex-none, or flex-1 min-h-0 inside a sized parent. */
  bodyClass: { type: String, default: 'h-[460px] flex-none' },
})
const emit = defineEmits(['sent', 'info'])

const info = ref(null)
const loadingInfo = ref(true)
const unavailable = ref(null) // { status, message }
const mode = ref('standard')
const scroller = ref(null)
const composer = ref(null)
const citeOpen = ref(false)
const citeTarget = ref({ source: null, index: 0 })

const { messages, isBusy, send, stop, retry, reset } = useChat({
  chatbotId: computed(() => props.chatbotId),
  mode,
  onSent: (text) => emit('sent', text),
})

const welcome = computed(() => info.value?.welcome_message || `Hi! I'm ${info.value?.name || 'your assistant'}. Ask me anything about my knowledge base.`)

async function loadInfo() {
  loadingInfo.value = true
  unavailable.value = null
  try {
    info.value = await getChatInfo(props.chatbotId)
  } catch (err) {
    const status = err.response?.status
    if (props.fallbackInfo && status !== 401 && status !== 403) {
      info.value = { agentic_enabled: true, ...props.fallbackInfo }
    } else {
      unavailable.value = { status, message: getErrorMessage(err) }
    }
  } finally {
    if (info.value?.default_mode) mode.value = info.value.default_mode
    if (info.value) emit('info', info.value)
    loadingInfo.value = false
  }
}

function openCite(message, index) {
  const source = message.sources?.[index]
  if (!source) return
  citeTarget.value = { source, index }
  citeOpen.value = true
}

function useSuggestion(text) {
  send(text)
}

function newChat() {
  reset()
  nextTick(() => composer.value?.focus())
}

watch(
  () => messages.value.map((m) => m.content.length).join(),
  async () => {
    await nextTick()
    const el = scroller.value
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 160) el.scrollTop = el.scrollHeight
  },
)
watch(() => messages.value.length, async () => {
  await nextTick()
  if (scroller.value) scroller.value.scrollTop = scroller.value.scrollHeight
})
watch(() => props.chatbotId, () => { reset(); loadInfo() })
onMounted(loadInfo)
</script>

<template>
  <section class="flex flex-col overflow-hidden rounded-lg border border-line bg-surface" aria-label="Chat">
    <header v-if="showHeader" class="flex items-center justify-between gap-3 border-b border-line px-4 py-2.5">
      <div class="flex min-w-0 items-center gap-2">
        <span class="h-2 w-2 shrink-0 rounded-full" :class="info ? 'bg-emerald-500' : 'bg-line-strong'" aria-hidden="true" />
        <div v-if="loadingInfo" class="h-4 w-32 animate-pulse rounded bg-subtle" />
        <h2 v-else class="truncate text-sm font-semibold text-fg">{{ info?.name || 'Chat' }}</h2>
      </div>
      <div class="flex items-center gap-1.5">
        <ModeToggle v-if="info?.agentic_enabled" v-model="mode" :disabled="isBusy" />
        <button
          v-if="messages.length"
          type="button"
          class="inline-flex h-8 w-8 items-center justify-center rounded-md text-muted hover:bg-subtle hover:text-fg"
          aria-label="Start a new conversation"
          v-tooltip.bottom="'New conversation'"
          @click="newChat"
        >
          <i class="pi pi-plus text-xs" aria-hidden="true" />
        </button>
      </div>
    </header>

    <ChatUnavailable v-if="unavailable" :status="unavailable.status" :message="unavailable.message" :class="bodyClass" @retry="loadInfo" />

    <template v-else>
      <div ref="scroller" class="space-y-5 overflow-y-auto px-4 py-5" :class="bodyClass" aria-live="polite" :aria-busy="isBusy">
        <div v-if="loadingInfo" class="space-y-3">
          <div class="h-4 w-2/3 animate-pulse rounded bg-subtle" />
          <div class="h-4 w-1/2 animate-pulse rounded bg-subtle" />
        </div>
        <template v-else>
          <ChatMessage :message="{ role: 'assistant', content: welcome, status: 'welcome', sources: [], steps: [] }" />
          <div v-if="!messages.length && suggestions.length" class="flex flex-wrap gap-2 pl-9">
            <button
              v-for="s in suggestions"
              :key="s"
              type="button"
              class="rounded-full border border-line px-3 py-1 text-xs text-fg-2 transition-colors hover:border-indigo-300 hover:bg-accent-soft hover:text-accent-fg"
              @click="useSuggestion(s)"
            >
              {{ s }}
            </button>
          </div>
          <ChatMessage
            v-for="(m, i) in messages"
            :key="m.id"
            :message="m"
            :is-last="i === messages.length - 1"
            :show-meta="showMeta"
            @cite="(idx) => openCite(m, idx)"
            @retry="retry"
          />
        </template>
      </div>
      <div class="border-t border-line bg-surface px-3 pb-2 pt-3">
        <ChatComposer ref="composer" :busy="isBusy" :disabled="loadingInfo" @send="send" @stop="stop" />
      </div>
    </template>

    <SourceDialog v-model:visible="citeOpen" :source="citeTarget.source" :index="citeTarget.index" />
  </section>
</template>
