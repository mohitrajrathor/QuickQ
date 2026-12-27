<script setup>
import { computed } from 'vue'
import Skeleton from 'primevue/skeleton'
import AdminCard from './AdminCard.vue'
import AdminEmptyState from './AdminEmptyState.vue'
import { formatNumber } from './format'

const props = defineProps({
  items: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
})

const max = computed(() => Math.max(1, ...props.items.map((i) => i.queries || 0)))
// Tailwind width buckets avoid inline styles while still showing magnitude.
const WIDTHS = ['w-1/12', 'w-2/12', 'w-3/12', 'w-4/12', 'w-5/12', 'w-6/12', 'w-7/12', 'w-8/12', 'w-9/12', 'w-10/12', 'w-11/12', 'w-full']
const widthClass = (q) => WIDTHS[Math.max(0, Math.ceil(((q || 0) / max.value) * 12) - 1)]
</script>

<template>
  <AdminCard title="Top chatbots" subtitle="By queries in the selected window" body-class="p-0">
    <div v-if="loading" class="space-y-3 p-5">
      <Skeleton v-for="n in 4" :key="n" height="1.75rem" />
    </div>
    <AdminEmptyState
      v-else-if="!items.length"
      icon="pi pi-comments"
      title="No chatbot traffic yet"
      message="Chatbots will be ranked here once they receive queries."
    />
    <ol v-else class="divide-y divide-line">
      <li v-for="(bot, i) in items" :key="bot.id" class="flex items-center gap-3 px-5 py-2.5">
        <span class="w-5 text-xs tabular-nums text-muted">{{ i + 1 }}</span>
        <div class="min-w-0 flex-1">
          <p class="truncate text-sm text-fg" :title="bot.name">{{ bot.name }}</p>
          <div class="mt-1 h-1 w-full rounded-full bg-subtle" aria-hidden="true">
            <div :class="['h-1 rounded-full bg-indigo-500', widthClass(bot.queries)]" />
          </div>
        </div>
        <span class="text-sm tabular-nums text-fg-2">{{ formatNumber(bot.queries) }}</span>
      </li>
    </ol>
  </AdminCard>
</template>
