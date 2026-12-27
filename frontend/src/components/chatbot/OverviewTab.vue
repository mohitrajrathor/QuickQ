<script setup>
import { computed, onMounted } from 'vue'
import StatCard from '@/components/ui/StatCard.vue'
import CodeTabs from '@/components/ui/CodeTabs.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useChatbotStore } from '@/stores/chatbot'
import { formatDateTime, timeAgo } from '@/utils/format'

const store = useChatbotStore()
const base = computed(() => `/dashboard/chatbots/${store.bot.id}`)
const chatUrl = computed(() => `${window.location.origin}/chat/${store.bot.id}`)
const latestEval = computed(() => store.evalRuns.find((r) => ['complete', 'completed'].includes(r.status)))
const loaded = computed(() => store.docsLoaded && store.keysLoaded && store.evalsLoaded)

const embed = computed(() => [
  { id: 'link', label: 'Link', code: chatUrl.value },
  {
    id: 'iframe',
    label: 'iframe',
    code: `<iframe\n  src="${chatUrl.value}"\n  title="${store.bot.name}"\n  width="400" height="600"\n  style="border:1px solid #e2e8f0;border-radius:12px"\n></iframe>`,
  },
])

const ACTIONS = [
  { tab: 'knowledge', icon: 'pi pi-upload', title: 'Add documents', text: 'Upload files or ingest a URL.' },
  { tab: 'playground', icon: 'pi pi-comments', title: 'Test answers', text: 'Chat in Standard or Agentic mode.' },
  { tab: 'evaluation', icon: 'pi pi-chart-bar', title: 'Measure quality', text: 'Run a RAGAS evaluation.' },
  { tab: 'api', icon: 'pi pi-key', title: 'Integrate', text: 'Create an API key and call the chat API.' },
]

onMounted(() => {
  store.loadDocuments().catch(() => {})
  store.loadKeys().catch(() => {})
  store.loadEvals().catch(() => {})
})
</script>

<template>
  <div class="space-y-6">
    <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <StatCard
label="Documents ready" :value="`${store.readyDocs.length} / ${store.documents.length}`" icon="pi pi-file" :loading="!loaded"
        :hint="store.processingDocs.length ? `${store.processingDocs.length} processing` : 'All documents indexed'" />
      <StatCard label="Active API keys" :value="store.activeKeys.length" icon="pi pi-key" :loading="!loaded" />
      <StatCard
label="Evaluation runs" :value="store.evalRuns.length" icon="pi pi-chart-bar" :loading="!loaded"
        :hint="latestEval ? `Last completed ${timeAgo(latestEval.created_at)}` : 'No completed runs yet'" />
      <StatCard label="Created" :value="formatDateTime(store.bot.created_at).split(',')[0]" icon="pi pi-calendar" />
    </div>

    <section aria-labelledby="actions-title">
      <h2 id="actions-title" class="mb-3 text-base font-semibold text-fg">Next steps</h2>
      <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <router-link v-for="a in ACTIONS" :key="a.tab" :to="`${base}/${a.tab}`" class="qq-card group flex items-start gap-3 p-4 transition-colors hover:border-indigo-300">
          <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-accent-soft text-accent-fg"><i :class="a.icon" class="text-xs" aria-hidden="true" /></span>
          <span>
            <span class="flex items-center gap-1 text-sm font-medium text-fg">{{ a.title }} <i class="pi pi-arrow-right text-[10px] opacity-0 transition-opacity group-hover:opacity-100" aria-hidden="true" /></span>
            <span class="mt-0.5 block text-xs text-muted">{{ a.text }}</span>
          </span>
        </router-link>
      </div>
    </section>

    <div class="grid gap-6 lg:grid-cols-2">
      <section class="qq-card p-5" aria-labelledby="embed-title">
        <h2 id="embed-title" class="text-base font-semibold text-fg">Share or embed</h2>
        <p class="mb-4 mt-1 text-sm text-muted">
          <template v-if="store.bot.access_type === 'public'">Anyone with this link can chat with your bot.</template>
          <template v-else>Restricted: visitors must sign in with an allowed email.</template>
        </p>
        <CodeTabs :snippets="embed" />
      </section>
      <section class="qq-card p-5" aria-labelledby="recent-docs">
        <div class="mb-3 flex items-center justify-between">
          <h2 id="recent-docs" class="text-base font-semibold text-fg">Recent documents</h2>
          <router-link :to="`${base}/knowledge`" class="qq-link text-xs">Manage</router-link>
        </div>
        <p v-if="store.docsLoaded && !store.documents.length" class="py-6 text-center text-sm text-muted">
          No documents yet. <router-link :to="`${base}/knowledge`" class="qq-link">Upload one</router-link> so the bot has something to answer from.
        </p>
        <ul v-else class="divide-y divide-line">
          <li v-for="d in store.documents.slice(0, 5)" :key="d.id" class="flex items-center justify-between gap-3 py-2.5">
            <span class="min-w-0 truncate text-sm text-fg-2">{{ d.filename || d.source_url }}</span>
            <StatusBadge :status="d.status" />
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>
