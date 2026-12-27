<script setup>
import Button from 'primevue/button'
import SectionHeading from './SectionHeading.vue'
import { GITHUB_URL } from '@/services/config'

const INCLUDED = [
  'Unlimited chatbots on your own deployment',
  'Standard and agentic RAG modes',
  'API keys, rate limiting and guardrails',
  'RAGAS evaluation runs',
  'Admin console with KPIs and settings',
  'MIT-licensed source code',
]
</script>

<template>
  <section id="pricing" class="scroll-mt-16 border-t border-line py-20">
    <div class="mx-auto max-w-6xl px-4 sm:px-6">
      <SectionHeading eyebrow="Pricing" title="Free and open source" description="Use the hosted demo to try it, then run it on your own infrastructure." />
      <div class="qq-card mx-auto grid max-w-3xl overflow-hidden md:grid-cols-[1fr_1.2fr]">
        <div class="border-b border-line p-8 md:border-b-0 md:border-r">
          <h3 class="text-sm font-semibold text-fg">Community</h3>
          <p class="mt-4 flex items-baseline gap-1">
            <span class="text-4xl font-semibold tracking-tight text-fg">$0</span>
            <span class="text-sm text-muted">forever</span>
          </p>
          <p class="mt-2 text-sm text-muted">You only pay for your own cloud resources and LLM usage.</p>
          <div class="mt-6 flex flex-col gap-2">
            <Button as="router-link" to="/register" label="Start building" class="w-full" />
            <Button as="a" :href="GITHUB_URL" target="_blank" rel="noopener" label="View on GitHub" icon="pi pi-github" severity="secondary" outlined class="w-full" />
          </div>
        </div>
        <ul class="space-y-3 p-8">
          <li v-for="item in INCLUDED" :key="item" class="flex items-start gap-2.5 text-sm text-fg-2">
            <i class="pi pi-check mt-0.5 text-xs text-indigo-500" aria-hidden="true" /> {{ item }}
          </li>
        </ul>
      </div>
    </div>
  </section>
</template>
