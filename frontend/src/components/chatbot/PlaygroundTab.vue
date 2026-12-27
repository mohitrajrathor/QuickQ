<script setup>
import { computed, onMounted } from 'vue'
import Message from 'primevue/message'
import ChatPanel from '@/components/chat/ChatPanel.vue'
import { useChatbotStore } from '@/stores/chatbot'
import { useAuthStore } from '@/stores/auth'
import { useOnboarding } from '@/composables/useOnboarding'

const store = useChatbotStore()
const auth = useAuthStore()
const { mark } = useOnboarding()

const base = computed(() => `/dashboard/chatbots/${store.bot.id}`)
const fallbackInfo = computed(() => ({ id: store.bot.id, name: store.bot.name, access_type: store.bot.access_type }))
const ownerBlocked = computed(
  () => store.bot.access_type === 'restricted' && !(store.bot.allowed_emails || []).includes(auth.user?.email),
)

const TIPS = [
  { icon: 'pi pi-bolt', text: 'Agentic mode plans and searches several times. Expand "agent steps" to see what it did.' },
  { icon: 'pi pi-bookmark', text: 'Click a citation like [1] to read the exact passage the answer used.' },
  { icon: 'pi pi-refresh', text: 'Edited instructions or documents? Start a new conversation to test them fresh.' },
  { icon: 'pi pi-chart-bar', text: 'Hover an answer to see latency, model and whether the fallback model was used.' },
]

onMounted(() => {
  if (!store.docsLoaded) store.loadDocuments().catch(() => {})
})
</script>

<template>
  <div class="grid gap-6 lg:grid-cols-[1fr_280px]">
    <div class="space-y-3">
      <Message v-if="store.docsLoaded && !store.readyDocs.length" severity="warn" :closable="false">
        No documents are ready yet, so answers won't have sources.
        <router-link :to="`${base}/knowledge`" class="font-medium underline">Add documents</router-link>
      </Message>
      <Message v-if="ownerBlocked" severity="info" :closable="false">
        This chatbot is restricted and your email isn't on its allow list.
        <router-link :to="`${base}/settings`" class="font-medium underline">Add yourself in Settings</router-link> to test it here.
      </Message>
      <ChatPanel
        :chatbot-id="store.bot.id"
        :fallback-info="fallbackInfo"
        show-meta
        body-class="h-[calc(100vh-430px)] min-h-[360px] flex-none"
        @sent="mark('chat')"
      />
    </div>
    <aside class="space-y-4" aria-label="Playground tips">
      <div class="qq-card p-4">
        <h2 class="text-sm font-semibold text-fg">Tips</h2>
        <ul class="mt-3 space-y-3">
          <li v-for="t in TIPS" :key="t.text" class="flex gap-2.5 text-xs leading-relaxed text-muted">
            <i :class="t.icon" class="mt-0.5 text-xs text-accent-fg" aria-hidden="true" /> {{ t.text }}
          </li>
        </ul>
      </div>
      <div class="qq-card p-4 text-xs text-muted">
        <p class="font-medium text-fg">Shortcuts</p>
        <p class="mt-2"><kbd class="qq-kbd">Enter</kbd> send · <kbd class="qq-kbd">Shift</kbd>+<kbd class="qq-kbd">Enter</kbd> new line · <kbd class="qq-kbd">Esc</kbd> stop</p>
      </div>
    </aside>
  </div>
</template>
