<script setup>
import ChatPanel from '@/components/chat/ChatPanel.vue'
import { DEMO_CHATBOT_ID, GITHUB_URL } from '@/services/config'

const SUGGESTIONS = ['What is QuickQ?', 'How does agentic mode work?', 'How are answers evaluated?']
</script>

<template>
  <ChatPanel v-if="DEMO_CHATBOT_ID" :chatbot-id="DEMO_CHATBOT_ID" :suggestions="SUGGESTIONS" show-meta body-class="h-[420px] flex-none" />
  <div v-else class="flex h-[480px] flex-col items-center justify-center rounded-lg border border-dashed border-line-strong bg-surface px-8 text-center">
    <div class="mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-accent-soft text-accent-fg">
      <i class="pi pi-comments" aria-hidden="true" />
    </div>
    <h3 class="text-sm font-semibold text-fg">Live demo isn't configured here</h3>
    <p class="mt-1 max-w-xs text-sm text-muted">
      Set <code class="rounded bg-subtle px-1 font-mono text-xs">VITE_DEMO_CHATBOT_ID</code> to the seeded demo chatbot
      to enable it, or create your own chatbot in a minute.
    </p>
    <div class="mt-4 flex gap-3 text-sm">
      <router-link to="/register" class="qq-link">Create a chatbot</router-link>
      <a :href="GITHUB_URL" target="_blank" rel="noopener" class="qq-link">Self-host guide</a>
    </div>
  </div>
</template>
