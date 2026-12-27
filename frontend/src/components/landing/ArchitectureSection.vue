<script setup>
import SectionHeading from './SectionHeading.vue'

const FLOW = [
  { label: 'Vue 3 SPA', sub: 'Vercel' },
  { label: 'FastAPI', sub: 'Google Cloud' },
  { label: 'Retriever', sub: 'pgvector + keyword' },
  { label: 'Groq LLM', sub: 'gpt-oss-120b → gpt-oss-20b' },
]
const STACK = [
  { group: 'Backend', items: ['FastAPI (async)', 'SQLModel + Alembic', 'Celery + Redis', 'PostgreSQL 16 + pgvector'] },
  { group: 'AI', items: ['BAAI/bge-small-en-v1.5 embeddings', 'unitary/toxic-bert guardrail', 'Groq: gpt-oss-120b primary', 'gpt-oss-20b fallback'] },
  { group: 'Quality', items: ['RAGAS evaluation', 'Pytest suite', 'GitHub Actions CI/CD'] },
  { group: 'Operations', items: ['Prometheus metrics', 'JSON logs + request IDs', 'Redis rate limiting', 'Google Cloud + Vercel'] },
]
</script>

<template>
  <section id="architecture" class="scroll-mt-16 border-t border-line py-20">
    <div class="mx-auto max-w-6xl px-4 sm:px-6">
      <SectionHeading eyebrow="Architecture" title="Built on boring, reliable infrastructure" description="Open components you can read, run locally with Docker Compose, and deploy to the cloud." />
      <div class="qq-card mb-8 flex flex-col items-stretch gap-3 p-6 md:flex-row md:items-center">
        <template v-for="(f, i) in FLOW" :key="f.label">
          <div class="flex-1 rounded-md border border-line bg-subtle px-4 py-3 text-center">
            <p class="text-sm font-semibold text-fg">{{ f.label }}</p>
            <p class="mt-0.5 text-xs text-muted">{{ f.sub }}</p>
          </div>
          <i v-if="i < FLOW.length - 1" class="pi pi-arrow-right rotate-90 self-center text-xs text-muted md:rotate-0" aria-hidden="true" />
        </template>
      </div>
      <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div v-for="s in STACK" :key="s.group" class="qq-card p-5">
          <h3 class="text-xs font-semibold uppercase tracking-wide text-muted">{{ s.group }}</h3>
          <ul class="mt-3 space-y-2">
            <li v-for="item in s.items" :key="item" class="flex items-start gap-2 text-sm text-fg-2">
              <span class="mt-2 h-1 w-1 shrink-0 rounded-full bg-indigo-500" aria-hidden="true" />{{ item }}
            </li>
          </ul>
        </div>
      </div>
    </div>
  </section>
</template>
