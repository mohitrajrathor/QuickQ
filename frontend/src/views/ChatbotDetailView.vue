<script setup>
import { computed, watch, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import Button from 'primevue/button'
import PageHeader from '@/components/ui/PageHeader.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import OverviewTab from '@/components/chatbot/OverviewTab.vue'
import KnowledgeTab from '@/components/chatbot/KnowledgeTab.vue'
import PlaygroundTab from '@/components/chatbot/PlaygroundTab.vue'
import SettingsTab from '@/components/chatbot/SettingsTab.vue'
import ApiKeysTab from '@/components/chatbot/ApiKeysTab.vue'
import EvaluationTab from '@/components/chatbot/EvaluationTab.vue'
import { useChatbotStore } from '@/stores/chatbot'
import { useUiStore } from '@/stores/ui'

const route = useRoute()
const store = useChatbotStore()
const ui = useUiStore()

const TABS = [
  { id: 'overview', label: 'Overview', icon: 'pi pi-home', component: OverviewTab },
  { id: 'knowledge', label: 'Knowledge base', icon: 'pi pi-database', component: KnowledgeTab },
  { id: 'playground', label: 'Playground', icon: 'pi pi-comments', component: PlaygroundTab },
  { id: 'evaluation', label: 'Evaluation', icon: 'pi pi-chart-bar', component: EvaluationTab },
  { id: 'api', label: 'API keys', icon: 'pi pi-key', component: ApiKeysTab },
  { id: 'settings', label: 'Settings', icon: 'pi pi-cog', component: SettingsTab },
]

const id = computed(() => route.params.id)
const tab = computed(() => TABS.find((t) => t.id === route.params.tab) || TABS[0])
const tabLink = (t) => `/dashboard/chatbots/${id.value}${t.id === 'overview' ? '' : `/${t.id}`}`
const chatUrl = computed(() => `/chat/${id.value}`)

watch(id, (value) => value && store.load(value), { immediate: true })
watch(
  () => [store.bot?.name, tab.value.label],
  ([name, label]) => {
    ui.setCrumbs([
      { label: 'Chatbots', to: '/dashboard' },
      { label: name || 'Chatbot', to: tabLink(TABS[0]) },
      ...(tab.value.id === 'overview' ? [] : [{ label }]),
    ])
    document.title = `${name ? `${name} · ` : ''}${label} · QuickQ`
  },
  { immediate: true },
)
onBeforeUnmount(() => store.stopPolling())
</script>

<template>
  <div>
    <div v-if="store.loading && !store.bot" class="space-y-3" aria-busy="true">
      <div class="h-6 w-56 animate-pulse rounded bg-subtle" />
      <div class="h-4 w-80 animate-pulse rounded bg-subtle" />
      <div class="mt-6 h-10 w-full animate-pulse rounded bg-subtle" />
    </div>

    <EmptyState
      v-else-if="store.error"
      :icon="store.error.status === 404 ? 'pi pi-search' : 'pi pi-exclamation-triangle'"
      :title="store.error.status === 404 ? 'Chatbot not found' : 'Could not load chatbot'"
      :description="store.error.message"
    >
      <Button as="router-link" to="/dashboard" label="Back to chatbots" severity="secondary" outlined size="small" />
      <Button v-if="store.error.status !== 404" label="Try again" icon="pi pi-refresh" size="small" @click="store.load(id)" />
    </EmptyState>

    <template v-else-if="store.bot">
      <PageHeader :title="store.bot.name">
        <template #meta>
          <div class="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted">
            <StatusBadge :status="store.bot.access_type" />
            <StatusBadge v-if="!store.bot.is_active" status="inactive" />
            <span class="font-mono">{{ store.bot.id }}</span>
          </div>
        </template>
        <template #actions>
          <Button as="a" :href="chatUrl" target="_blank" rel="noopener" label="Open chat page" icon="pi pi-external-link" severity="secondary" outlined size="small" />
          <Button as="router-link" :to="tabLink(TABS[2])" label="Test in playground" icon="pi pi-comments" size="small" />
        </template>
      </PageHeader>

      <nav class="-mx-4 mb-6 overflow-x-auto border-b border-line px-4 sm:mx-0 sm:px-0" aria-label="Chatbot sections">
        <ul class="flex min-w-max gap-1">
          <li v-for="t in TABS" :key="t.id">
            <router-link
              :to="tabLink(t)"
              class="-mb-px inline-flex items-center gap-2 border-b-2 px-3 py-2.5 text-sm font-medium transition-colors"
              :class="t.id === tab.id ? 'border-indigo-500 text-fg' : 'border-transparent text-muted hover:border-line-strong hover:text-fg'"
              :aria-current="t.id === tab.id ? 'page' : undefined"
            >
              <i :class="t.icon" class="text-xs" aria-hidden="true" /> {{ t.label }}
            </router-link>
          </li>
        </ul>
      </nav>

      <KeepAlive :include="['PlaygroundTab']">
        <component :is="tab.component" :key="tab.id" />
      </KeepAlive>
    </template>
  </div>
</template>
