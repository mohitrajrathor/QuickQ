// Declarative schema for the admin settings form. Field keys match the
// PlatformSettings contract exactly. Ranges mirror backend validation; the
// backend remains the source of truth and its 422 errors are surfaced as-is.
export const GROQ_MODELS = [
  { label: 'openai/gpt-oss-120b', value: 'openai/gpt-oss-120b' },
  { label: 'openai/gpt-oss-20b', value: 'openai/gpt-oss-20b' },
  { label: 'qwen/qwen3.8-27b', value: 'qwen/qwen3.8-27b' },
]

// NVIDIA NIM models verified for chat + tool calling (others timed out or 404ed).
export const NIM_MODELS = [{ label: 'qwen/qwen4-35b-a3b', value: 'qwen/qwen4-35b-a3b' }]

export const SETTINGS_SECTIONS = [
  {
    id: 'llm',
    title: 'LLM',
    icon: 'pi pi-sparkles',
    description: 'Groq models used to generate answers, with NVIDIA NIM as a slow last resort.',
    fields: [
      { key: 'llm_primary_model', type: 'model', label: 'Primary model', help: 'Used for every answer unless it fails or times out.' },
      { key: 'llm_fallback_model', type: 'model', label: 'Fallback model', help: 'Smaller, faster model used when the primary is unavailable.' },
      { key: 'fallback_enabled', type: 'toggle', label: 'Automatic fallback', help: 'Retry with the fallback model on primary errors, timeouts or rate limits.',
        danger: { when: false, header: 'Disable LLM fallback?', message: 'If the primary model fails or is rate limited, users will see errors instead of a fallback answer.' } },
      { key: 'nim_fallback_enabled', type: 'toggle', label: 'NVIDIA NIM backup', help: 'Slow (5-30s); used only when both Groq models fail. Requires automatic fallback.' },
      { key: 'nim_model', type: 'model', label: 'NIM backup model', options: NIM_MODELS, help: 'Slow (5-30s); used only when both Groq models fail.' },
    ],
  },
  {
    id: 'rag',
    title: 'Retrieval (RAG)',
    icon: 'pi pi-search',
    description: 'How context is retrieved and how agentic mode behaves.',
    fields: [
      { key: 'default_rag_mode', type: 'select', label: 'Default mode', help: 'Mode used when a request does not specify one.',
        options: [{ label: 'Standard', value: 'standard' }, { label: 'Agentic', value: 'agentic' }] },
      { key: 'agentic_enabled', type: 'toggle', label: 'Agentic RAG', help: 'Allow multi-step plan, search, rewrite and reflect loops.' },
      { key: 'agentic_max_steps', type: 'number', label: 'Agentic max steps', help: 'Upper bound on reasoning steps per query (1 to 10).', min: 1, max: 10 },
      { key: 'top_k', type: 'number', label: 'Top-K chunks', help: 'Chunks passed to the model as context (1 to 20).', min: 1, max: 20 },
      { key: 'hybrid_search_enabled', type: 'toggle', label: 'Hybrid search', help: 'Combine vector similarity with keyword (full-text) search.' },
      { key: 'rerank_enabled', type: 'toggle', label: 'Re-ranking', help: 'Re-rank retrieved chunks before building the prompt.' },
    ],
  },
  {
    id: 'safety',
    title: 'Safety & guardrails',
    icon: 'pi pi-shield',
    description: 'Input and output moderation.',
    fields: [
      { key: 'guardrails_enabled', type: 'toggle', label: 'Guardrails', help: 'Screen messages and answers for toxicity.',
        danger: { when: false, header: 'Disable guardrails?', message: 'Toxic input and output will no longer be blocked on any chatbot.' } },
      { key: 'toxicity_threshold', type: 'slider', label: 'Toxicity threshold', help: 'Block when the toxicity score is at or above this value. Lower is stricter.', min: 0.01, max: 1, step: 0.01 },
      { key: 'prompt_injection_enabled', type: 'toggle', label: 'Prompt-injection detection', help: 'Block attempts to override system instructions.',
        danger: { when: false, header: 'Disable prompt-injection detection?', message: 'Users may be able to override the system prompt and extract instructions.' } },
    ],
  },
  {
    id: 'limits',
    title: 'Limits',
    icon: 'pi pi-gauge',
    description: 'Abuse protection and quotas.',
    fields: [
      { key: 'rate_limit_per_minute', type: 'number', label: 'Rate limit', suffix: 'req / min', help: 'Per API key, user or IP (1 to 10,000).', min: 1, max: 10000 },
      { key: 'max_documents_per_chatbot', type: 'number', label: 'Max documents per chatbot', help: 'Upload quota per chatbot (1 to 1,000).', min: 1, max: 1000 },
    ],
  },
  {
    id: 'platform',
    title: 'Platform',
    icon: 'pi pi-server',
    description: 'Global switches. Changes apply to all tenants within about 30 seconds.',
    fields: [
      { key: 'signups_enabled', type: 'toggle', label: 'Public sign-ups', help: 'Allow new accounts to register.',
        danger: { when: false, header: 'Disable sign-ups?', message: 'New visitors will not be able to create accounts. Existing users are unaffected.' } },
      { key: 'maintenance_mode', type: 'toggle', label: 'Maintenance mode', help: 'Pause chat for all chatbots and show a maintenance notice.',
        danger: { when: true, header: 'Enable maintenance mode?', message: 'All chatbots will stop answering on the web widget and API until maintenance mode is turned off.', acceptLabel: 'Enable maintenance' } },
    ],
  },
]

export const ALL_FIELDS = SETTINGS_SECTIONS.flatMap((s) => s.fields)

// Returns { [key]: message } for invalid fields.
export function validateSettings(form) {
  const errors = {}
  for (const f of ALL_FIELDS) {
    const v = form[f.key]
    if (f.type === 'number' || f.type === 'slider') {
      if (typeof v !== 'number' || Number.isNaN(v)) errors[f.key] = 'Required'
      else if (v < f.min || v > f.max) errors[f.key] = `Must be between ${f.min} and ${f.max}`
      else if (f.type === 'number' && !Number.isInteger(v)) errors[f.key] = 'Must be a whole number'
    }
    if (f.type === 'model' && !String(v || '').trim()) errors[f.key] = 'Model name is required'
  }
  if (form.fallback_enabled && form.llm_primary_model && form.llm_primary_model === form.llm_fallback_model) {
    errors.llm_fallback_model = 'Fallback model should differ from the primary model'
  }
  if (form.default_rag_mode === 'agentic' && !form.agentic_enabled) {
    errors.default_rag_mode = 'Enable Agentic RAG to make it the default mode'
  }
  return errors
}
