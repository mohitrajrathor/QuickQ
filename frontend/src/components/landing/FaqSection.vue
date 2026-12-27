<script setup>
import SectionHeading from './SectionHeading.vue'

const FAQ = [
  { q: 'What is the difference between Standard and Agentic mode?', a: 'Standard mode retrieves once and answers, which is fastest. Agentic mode lets the model plan, rewrite the query, search several times and check its own draft before answering. It is slower but handles multi-part and vague questions better. You can see each step it took.' },
  { q: 'Which file types can I upload?', a: 'PDF, DOCX, TXT and Markdown files, plus public web pages by URL. Files are chunked and embedded in the background; the knowledge base page shows the status of each document.' },
  { q: 'How do you stop the model from making things up?', a: 'Answers are generated only from retrieved passages and cite them inline. You can measure faithfulness with the built-in RAGAS evaluation, and the bot is instructed to say when the knowledge base does not contain the answer.' },
  { q: 'What happens if the LLM provider is down or slow?', a: 'QuickQ calls gpt-oss-120b on Groq first and automatically retries with gpt-oss-20b if the primary model errors or times out. Fallback usage is tracked on the admin dashboard.' },
  { q: 'Is my data shared between chatbots?', a: 'No. Every query is scoped to a single chatbot. Restricted chatbots additionally require the visitor to sign in with an allowed email address.' },
  { q: 'Can I self-host it?', a: 'Yes. The whole stack runs with one Docker Compose command. The README covers local setup and the cloud deployment pipeline.' },
]
</script>

<template>
  <section id="faq" class="scroll-mt-16 border-t border-line bg-surface py-20">
    <div class="mx-auto max-w-3xl px-4 sm:px-6">
      <SectionHeading eyebrow="FAQ" title="Questions, answered" />
      <div class="divide-y divide-line rounded-lg border border-line">
        <details v-for="item in FAQ" :key="item.q" class="group px-5 [&_summary::-webkit-details-marker]:hidden">
          <summary class="flex cursor-pointer list-none items-center justify-between gap-4 py-4 text-sm font-medium text-fg">
            {{ item.q }}
            <i class="pi pi-plus text-xs text-muted transition-transform group-open:rotate-45" aria-hidden="true" />
          </summary>
          <p class="pb-4 text-sm leading-relaxed text-muted">{{ item.a }}</p>
        </details>
      </div>
    </div>
  </section>
</template>
