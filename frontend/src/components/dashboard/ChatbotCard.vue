<script setup>
import { ref } from 'vue'
import Menu from 'primevue/menu'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { timeAgo } from '@/utils/format'

defineProps({
  bot: { type: Object, required: true },
  docCount: { type: Number, default: null },
})
const emit = defineEmits(['open', 'delete', 'copy-link'])
const menu = ref(null)

const items = [
  { label: 'Open', icon: 'pi pi-arrow-right', command: () => emit('open', 'overview') },
  { label: 'Playground', icon: 'pi pi-comments', command: () => emit('open', 'playground') },
  { label: 'Copy chat link', icon: 'pi pi-link', command: () => emit('copy-link') },
  { separator: true },
  { label: 'Delete…', icon: 'pi pi-trash', class: 'text-red-600', command: () => emit('delete') },
]
</script>

<template>
  <article class="qq-card group relative flex flex-col p-5 transition-colors hover:border-line-strong">
    <div class="flex items-start justify-between gap-3">
      <div class="flex min-w-0 items-center gap-3">
        <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-accent-soft text-sm font-semibold text-accent-fg" aria-hidden="true">
          {{ bot.name.slice(0, 1).toUpperCase() }}
        </span>
        <div class="min-w-0">
          <h3 class="truncate text-sm font-semibold text-fg">
            <router-link :to="`/dashboard/chatbots/${bot.id}`" class="after:absolute after:inset-0 focus:outline-none">{{ bot.name }}</router-link>
          </h3>
          <p class="text-xs text-muted">Created {{ timeAgo(bot.created_at) }}</p>
        </div>
      </div>
      <button
        type="button"
        class="relative z-10 inline-flex h-7 w-7 items-center justify-center rounded-md text-muted hover:bg-subtle hover:text-fg"
        :aria-label="`Actions for ${bot.name}`"
        aria-haspopup="menu"
        @click.stop="menu.toggle($event)"
      >
        <i class="pi pi-ellipsis-h text-xs" aria-hidden="true" />
      </button>
      <Menu ref="menu" :model="items" popup />
    </div>
    <p class="mt-3 line-clamp-2 min-h-[2.5rem] text-xs leading-relaxed text-muted">{{ bot.instructions }}</p>
    <div class="mt-4 flex items-center gap-2 border-t border-line pt-3 text-xs text-muted">
      <StatusBadge :status="bot.access_type" />
      <span class="ml-auto inline-flex items-center gap-1">
        <i class="pi pi-file text-[11px]" aria-hidden="true" />
        <span v-if="docCount == null" class="inline-block h-3 w-6 animate-pulse rounded bg-subtle" />
        <template v-else>{{ docCount }} doc{{ docCount === 1 ? '' : 's' }}</template>
      </span>
    </div>
  </article>
</template>
