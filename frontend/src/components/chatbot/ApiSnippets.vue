<script setup>
import { computed } from 'vue'
import CodeTabs from '@/components/ui/CodeTabs.vue'
import { API_BASE_URL, API_DOCS_URL } from '@/services/config'

const props = defineProps({
  chatbotId: { type: String, required: true },
  apiKey: { type: String, default: '' },
})

const key = computed(() => props.apiKey || 'YOUR_API_KEY')
const url = computed(() => `${API_BASE_URL}/chat/${props.chatbotId}`)

const snippets = computed(() => [
  {
    id: 'curl',
    label: 'cURL',
    code: `curl -X POST "${url.value}" \\
  -H "X-API-Key: ${key.value}" \\
  -H "Content-Type: application/json" \\
  -d '{"message": "How do I reset my password?", "mode": "standard"}'`,
  },
  {
    id: 'python',
    label: 'Python',
    code: `import requests

resp = requests.post(
    "${url.value}",
    headers={"X-API-Key": "${key.value}"},
    json={
        "message": "How do I reset my password?",
        "mode": "agentic",          # or "standard"
        "history": [],              # up to 10 previous turns
    },
    timeout=60,
)
resp.raise_for_status()
data = resp.json()
print(data["answer"])
for i, src in enumerate(data["sources"], start=1):
    print(f"[{i}] {src['source']} (page {src.get('page')})")`,
  },
  {
    id: 'js',
    label: 'JavaScript',
    code: `const res = await fetch("${url.value}", {
  method: "POST",
  headers: {
    "X-API-Key": "${key.value}",
    "Content-Type": "application/json",
  },
  body: JSON.stringify({ message: "How do I reset my password?", mode: "standard" }),
});

if (res.status === 429) {
  console.warn(\`Rate limited, retry in \${res.headers.get("Retry-After")}s\`);
} else {
  const { answer, sources } = await res.json();
  console.log(answer, sources);
}`,
  },
  {
    id: 'stream',
    label: 'Streaming (SSE)',
    code: `curl -N -X POST "${url.value}" \\
  -H "X-API-Key: ${key.value}" \\
  -H "Content-Type: application/json" \\
  -H "Accept: text/event-stream" \\
  -d '{"message": "Summarise the refund policy", "stream": true}'

# Events: step, sources, token {"t": "..."}, done, error`,
  },
])
</script>

<template>
  <section aria-labelledby="snippets-title">
    <div class="mb-3 flex items-end justify-between gap-2">
      <div>
        <h2 id="snippets-title" class="text-base font-semibold text-fg">Call the chat API</h2>
        <p class="mt-0.5 text-xs text-muted">Keep keys on your server. Never ship them in browser code.</p>
      </div>
      <a :href="API_DOCS_URL" target="_blank" rel="noopener" class="qq-link text-xs">Full API reference <i class="pi pi-external-link text-[10px]" aria-hidden="true" /></a>
    </div>
    <CodeTabs :snippets="snippets" />
  </section>
</template>
