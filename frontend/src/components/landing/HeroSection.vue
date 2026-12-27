<script setup>
import Button from 'primevue/button'
import DemoChat from './DemoChat.vue'
import { GITHUB_URL, DEMO_CHATBOT_ID } from '@/services/config'

const POINTS = ['Answers cite their sources', 'Agentic multi-step retrieval', 'Guardrails on input and output']
</script>

<template>
  <section class="relative overflow-hidden">
    <div class="qq-grid-bg pointer-events-none absolute inset-0 opacity-60" aria-hidden="true" />
    <div class="relative mx-auto grid max-w-6xl items-center gap-12 px-4 pb-16 pt-14 sm:px-6 lg:grid-cols-[1.05fr_1fr] lg:pt-20">
      <div>
        <a :href="GITHUB_URL" target="_blank" rel="noopener" class="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3 py-1 text-xs font-medium text-fg-2 hover:border-indigo-300">
          <span class="rounded-full bg-accent-soft px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-accent-fg">Open source</span>
          Self-host it or use the hosted demo
          <i class="pi pi-arrow-right text-[10px]" aria-hidden="true" />
        </a>
        <h1 class="mt-5 text-4xl font-semibold leading-[1.1] tracking-tight text-fg sm:text-5xl">
          Turn your docs into an AI assistant that
          <span class="text-indigo-600 dark:text-indigo-400">shows its sources.</span>
        </h1>
        <p class="mt-5 max-w-xl text-base leading-relaxed text-muted">
          QuickQ is a multi-tenant RAG platform. Upload PDFs, Word files or URLs, and get a chatbot that answers with inline
          citations, embeds anywhere through an API key, and is measured with RAGAS so you know how accurate it is.
        </p>
        <ul class="mt-6 space-y-2">
          <li v-for="p in POINTS" :key="p" class="flex items-center gap-2 text-sm text-fg-2">
            <i class="pi pi-check-circle text-emerald-500" aria-hidden="true" /> {{ p }}
          </li>
        </ul>
        <div class="mt-8 flex flex-wrap gap-3">
          <Button as="router-link" to="/register" label="Build your chatbot" icon="pi pi-arrow-right" icon-pos="right" />
          <Button as="a" href="#how" label="See how it works" severity="secondary" outlined />
        </div>
        <p class="mt-3 text-xs text-muted">Free forever. No credit card. Ready in about two minutes.</p>
      </div>
      <div id="demo" class="scroll-mt-20">
        <p v-if="DEMO_CHATBOT_ID" class="mb-2 flex items-center gap-2 text-xs font-medium text-muted">
          <span class="relative flex h-2 w-2"><span class="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" /><span class="relative inline-flex h-2 w-2 rounded-full bg-emerald-500" /></span>
          Live demo, answering from QuickQ's own documentation
        </p>
        <DemoChat />
      </div>
    </div>
  </section>
</template>
