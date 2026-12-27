<script setup>
import SectionHeading from './SectionHeading.vue'

const FEATURES = [
  { icon: 'pi pi-bolt', title: 'Agentic RAG', text: 'An agent plans, rewrites the query, searches again and reflects before answering hard multi-part questions. Every step is shown to the user.' },
  { icon: 'pi pi-search', title: 'Hybrid search and rerank', text: 'pgvector similarity plus keyword search, fused and reranked so exact terms like error codes and SKUs are never missed.' },
  { icon: 'pi pi-bookmark', title: 'Inline citations', text: 'Each claim links to the passage it came from, with page numbers, so readers can verify instead of trusting blindly.' },
  { icon: 'pi pi-shield', title: 'Guardrails', text: 'Toxicity classification and prompt-injection detection on both the question and the answer, with admin-tunable thresholds.' },
  { icon: 'pi pi-chart-bar', title: 'RAGAS evaluation', text: 'Upload a question/answer CSV and get faithfulness, relevancy, context precision and recall for each chatbot.' },
  { icon: 'pi pi-key', title: 'API keys', text: 'Hashed, revocable keys per chatbot. Call the chat API from any backend with curl, Python or JavaScript.' },
  { icon: 'pi pi-stopwatch', title: 'Rate limiting and fallback', text: 'Per-key and per-IP limits with standard headers. A fallback LLM takes over automatically when the primary model errors or times out.' },
  { icon: 'pi pi-desktop', title: 'Observability', text: 'Structured JSON logs with request IDs, Prometheus metrics, health checks and an admin console with live KPIs.' },
]
</script>

<template>
  <section id="features" class="scroll-mt-16 border-t border-line py-20">
    <div class="mx-auto max-w-6xl px-4 sm:px-6">
      <SectionHeading eyebrow="Features" title="Production RAG, not a notebook demo" description="Everything a team needs to put a document assistant in front of real users and keep it trustworthy." />
      <div class="grid gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-2 lg:grid-cols-4">
        <article v-for="f in FEATURES" :key="f.title" class="bg-surface p-6">
          <div class="flex h-9 w-9 items-center justify-center rounded-md bg-accent-soft text-accent-fg">
            <i :class="f.icon" class="text-sm" aria-hidden="true" />
          </div>
          <h3 class="mt-4 text-sm font-semibold text-fg">{{ f.title }}</h3>
          <p class="mt-1.5 text-sm leading-relaxed text-muted">{{ f.text }}</p>
        </article>
      </div>
    </div>
  </section>
</template>
