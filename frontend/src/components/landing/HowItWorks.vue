<script setup>
import SectionHeading from './SectionHeading.vue'

const STEPS = [
  { n: 1, title: 'Create a chatbot', text: 'Give it a name and instructions, then choose public or restricted to a list of emails.' },
  { n: 2, title: 'Add knowledge', text: 'Drop in PDF, DOCX, TXT or Markdown files, or paste a URL. A background worker chunks and embeds them.' },
  { n: 3, title: 'Test in the playground', text: 'Ask questions, compare Standard and Agentic modes, and inspect citations and agent steps.' },
  { n: 4, title: 'Ship and measure', text: 'Create an API key, embed the chat, and run a RAGAS evaluation to track quality over time.' },
]
</script>

<template>
  <section id="how" class="scroll-mt-16 border-t border-line bg-surface py-20">
    <div class="mx-auto max-w-6xl px-4 sm:px-6">
      <SectionHeading eyebrow="How it works" title="From documents to a cited answer in four steps" />
      <ol class="grid gap-6 md:grid-cols-4">
        <li v-for="s in STEPS" :key="s.n" class="relative">
          <div class="flex items-center gap-3">
            <span class="flex h-8 w-8 items-center justify-center rounded-full border border-indigo-200 bg-accent-soft font-mono text-sm font-semibold text-accent-fg dark:border-indigo-500/30">{{ s.n }}</span>
            <span v-if="s.n < 4" class="hidden h-px flex-1 bg-line md:block" aria-hidden="true" />
          </div>
          <h3 class="mt-4 text-sm font-semibold text-fg">{{ s.title }}</h3>
          <p class="mt-1.5 text-sm leading-relaxed text-muted">{{ s.text }}</p>
        </li>
      </ol>
    </div>
  </section>
</template>
