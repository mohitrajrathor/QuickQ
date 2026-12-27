<script setup>
import AppLogo from '@/components/ui/AppLogo.vue'
import ThemeToggle from '@/components/ui/ThemeToggle.vue'

defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
})

const HIGHLIGHTS = [
  { icon: 'pi pi-bookmark', text: 'Every answer cites the passage it came from' },
  { icon: 'pi pi-bolt', text: 'Agentic mode for multi-step questions' },
  { icon: 'pi pi-chart-bar', text: 'RAGAS scores to prove answer quality' },
]
</script>

<template>
  <div class="grid min-h-screen bg-app lg:grid-cols-2">
    <div class="flex flex-col px-6 py-6 sm:px-12">
      <div class="flex items-center justify-between">
        <AppLogo />
        <ThemeToggle />
      </div>
      <main id="main" class="flex flex-1 items-center justify-center py-12">
        <div class="w-full max-w-sm">
          <h1 class="text-2xl font-semibold tracking-tight text-fg">{{ title }}</h1>
          <p v-if="subtitle" class="mt-1.5 text-sm text-muted">{{ subtitle }}</p>
          <div class="mt-8">
            <slot />
          </div>
          <div class="mt-6 text-center text-sm text-muted">
            <slot name="footer" />
          </div>
        </div>
      </main>
      <p class="text-center text-xs text-muted">
        <router-link to="/" class="hover:text-fg">← Back to home</router-link>
      </p>
    </div>
    <aside class="relative hidden overflow-hidden border-l border-line bg-slate-950 lg:flex lg:flex-col lg:justify-center lg:px-16" aria-hidden="true">
      <div class="qq-grid-bg absolute inset-0 opacity-[0.07] [--qq-line:#ffffff]" />
      <div class="relative max-w-md">
        <p class="text-xs font-semibold uppercase tracking-widest text-indigo-300">QuickQ</p>
        <h2 class="mt-3 text-3xl font-semibold leading-tight tracking-tight text-white">Answers your users can trust, from documents you already have.</h2>
        <ul class="mt-8 space-y-4">
          <li v-for="h in HIGHLIGHTS" :key="h.text" class="flex items-center gap-3 text-sm text-slate-300">
            <span class="flex h-8 w-8 items-center justify-center rounded-md bg-white/5 text-indigo-300 ring-1 ring-white/10"><i :class="h.icon" class="text-xs" /></span>
            {{ h.text }}
          </li>
        </ul>
      </div>
    </aside>
  </div>
</template>
