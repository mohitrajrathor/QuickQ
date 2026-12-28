<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { adminApi, adminErrorMessage } from '@/services/admin'
import AdminPageHeader from '@/components/admin/AdminPageHeader.vue'
import OverviewToolbar from '@/components/admin/OverviewToolbar.vue'
import AdminErrorState from '@/components/admin/AdminErrorState.vue'
import OverviewKpiGrid from '@/components/admin/OverviewKpiGrid.vue'
import TotalsStrip from '@/components/admin/TotalsStrip.vue'
import TrendChart from '@/components/admin/TrendChart.vue'
import BreakdownCard from '@/components/admin/BreakdownCard.vue'
import TopChatbotsCard from '@/components/admin/TopChatbotsCard.vue'
import EvalCard from '@/components/admin/EvalCard.vue'
import SystemHealthCard from '@/components/admin/SystemHealthCard.vue'
import { useAutoRefresh } from '@/components/admin/useAutoRefresh'
import { formatBucket, formatLatency, formatNumber } from '@/components/admin/format'

// Categorical slots validated (dataviz validator, all-pairs) for both surfaces:
// queries / errors / blocked = indigo / red / amber. Legend + table view carry identity.
const COLORS = {
  queries: { light: '#4F46E5', dark: '#818CF8' },
  errors: { light: '#EC4647', dark: '#DC3D43' },
  blocked: { light: '#F2A600', dark: '#CC8F00' },
}

const stored = localStorage.getItem('qq_admin_range')
const range = ref(['24h', '7d', '30d'].includes(stored) ? stored : '24h')
const kpis = ref(null)
const system = ref(null)
const loading = ref(true)
const refreshing = ref(false)
const error = ref('')
const systemError = ref('')

const labels = computed(() => (kpis.value?.timeseries || []).map((p) => formatBucket(p.bucket, range.value)))
const series = (key) => (kpis.value?.timeseries || []).map((p) => p[key] ?? 0)
const volumeSeries = computed(() => [
  { key: 'queries', label: 'Queries', color: COLORS.queries, data: series('queries') },
  { key: 'errors', label: 'Errors', color: COLORS.errors, data: series('errors') },
  { key: 'blocked', label: 'Blocked', color: COLORS.blocked, data: series('blocked') },
])
const latencySeries = computed(() => [
  { key: 'p95', label: 'p95 latency', color: COLORS.queries, data: series('p95_latency_ms') },
])
const modeItems = computed(() => [
  { key: 'standard', label: 'Standard RAG', icon: 'pi pi-search', value: kpis.value?.by_mode?.standard || 0 },
  { key: 'agentic', label: 'Agentic RAG', icon: 'pi pi-sitemap', value: kpis.value?.by_mode?.agentic || 0 },
])
const providerItems = computed(() => [
  { key: 'groq', label: 'Groq', icon: 'pi pi-bolt', value: kpis.value?.by_provider?.groq || 0 },
  { key: 'nim', label: 'NVIDIA NIM (slow backup)', icon: 'pi pi-clock', value: kpis.value?.by_provider?.nim || 0 },
])
const channelItems = computed(() => [
  { key: 'web', label: 'Web widget', icon: 'pi pi-globe', value: kpis.value?.by_channel?.web || 0 },
  { key: 'api', label: 'API', icon: 'pi pi-code', value: kpis.value?.by_channel?.api || 0 },
])

async function fetchAll({ silent = false } = {}) {
  if (!silent) loading.value = !kpis.value
  refreshing.value = true
  const [k, s] = await Promise.allSettled([adminApi.getKpis(range.value), adminApi.getSystem()])
  if (k.status === 'fulfilled') {
    kpis.value = k.value
    error.value = ''
  } else if (!silent || !kpis.value) {
    error.value = adminErrorMessage(k.reason, 'Could not load KPIs.')
  }
  if (s.status === 'fulfilled') {
    system.value = s.value
    systemError.value = ''
  } else {
    systemError.value = adminErrorMessage(s.reason, 'Health check failed.')
  }
  loading.value = false
  refreshing.value = false
}

const { run, lastUpdated, lastUpdatedLabel } = useAutoRefresh(fetchAll, 30000)

watch(range, (r) => {
  localStorage.setItem('qq_admin_range', r)
  kpis.value = null
  run()
})

onMounted(() => run())
</script>

<template>
  <div>
    <AdminPageHeader title="Overview" description="Platform health, usage and RAG quality at a glance.">
      <template #actions>
        <OverviewToolbar
          v-model:range="range"
          :refreshing="refreshing"
          :last-updated="lastUpdated"
          :last-updated-label="lastUpdatedLabel"
          @refresh="run()"
        />
      </template>
    </AdminPageHeader>

    <AdminErrorState v-if="error && !kpis" :message="error" :retrying="refreshing" @retry="run()" />

    <div v-else class="space-y-6">
      <TotalsStrip :totals="kpis?.totals" :loading="loading" />
      <OverviewKpiGrid :window="kpis?.window" :loading="loading" />

      <div class="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <TrendChart
          class="xl:col-span-2"
          title="Query volume"
          subtitle="Queries, errors and guardrail blocks per bucket"
          :labels="labels"
          :series="volumeSeries"
          :format="formatNumber"
          :loading="loading"
        />
        <SystemHealthCard :system="system" :loading="loading && !system" :error="systemError" />
      </div>

      <div class="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <TrendChart
          class="xl:col-span-2"
          title="p95 latency"
          subtitle="95th percentile end-to-end RAG latency"
          :labels="labels"
          :series="latencySeries"
          :format="formatLatency"
          :loading="loading"
        />
        <EvalCard :evaluation="kpis?.latest_eval" :loading="loading" />
      </div>

      <div class="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <BreakdownCard title="By RAG mode" subtitle="Standard vs agentic retrieval" :items="modeItems" :loading="loading" />
        <BreakdownCard title="By LLM provider" subtitle="Groq vs NIM last-resort tier" :items="providerItems" :loading="loading" />
        <BreakdownCard title="By channel" subtitle="Web widget vs API key" :items="channelItems" :loading="loading" />
        <TopChatbotsCard :items="kpis?.top_chatbots || []" :loading="loading" />
      </div>
    </div>
  </div>
</template>
