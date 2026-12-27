<script setup>
import Skeleton from 'primevue/skeleton'

// tone: neutral | good | warn | bad — always paired with an icon + text hint.
const props = defineProps({
  label: { type: String, required: true },
  value: { type: String, default: '' },
  caption: { type: String, default: '' },
  icon: { type: String, default: 'pi pi-chart-bar' },
  tone: { type: String, default: 'neutral' },
  toneLabel: { type: String, default: '' },
  hint: { type: String, default: '' },
  loading: { type: Boolean, default: false },
})

const TONES = {
  neutral: { chip: 'bg-accent-soft text-accent-fg', badge: '', icon: '' },
  good: { chip: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-400', badge: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-400', icon: 'pi pi-check-circle' },
  warn: { chip: 'bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-400', badge: 'bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-400', icon: 'pi pi-exclamation-circle' },
  bad: { chip: 'bg-red-50 text-red-700 dark:bg-red-500/10 dark:text-red-400', badge: 'bg-red-50 text-red-700 dark:bg-red-500/10 dark:text-red-400', icon: 'pi pi-times-circle' },
}
const t = () => TONES[props.tone] || TONES.neutral
</script>

<template>
  <div class="flex min-h-[7.5rem] flex-col rounded-lg border border-line bg-surface p-4" :title="hint || undefined">
    <div class="flex items-center justify-between gap-2">
      <span class="text-xs font-medium uppercase tracking-wide text-muted">{{ label }}</span>
      <span :class="['flex h-7 w-7 items-center justify-center rounded-md', t().chip]" aria-hidden="true">
        <i :class="[icon, 'text-sm']" />
      </span>
    </div>
    <template v-if="loading">
      <Skeleton width="5rem" height="1.75rem" class="mt-3" />
      <Skeleton width="8rem" height="0.75rem" class="mt-2" />
    </template>
    <template v-else>
      <p class="mt-2 text-2xl font-semibold tabular-nums text-fg">{{ value }}</p>
      <div class="mt-1 flex flex-wrap items-center gap-2">
        <span
          v-if="toneLabel && tone !== 'neutral'"
          :class="['inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs font-medium', t().badge]"
        >
          <i :class="[t().icon, 'text-[0.7rem]']" aria-hidden="true" />{{ toneLabel }}
        </span>
        <span v-if="caption" class="text-xs text-muted">{{ caption }}</span>
      </div>
    </template>
  </div>
</template>
