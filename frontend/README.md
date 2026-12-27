# QuickQ Frontend

Vue 3 (`<script setup>`) + PrimeVue 4 (Aura preset, slate/indigo) + Tailwind CSS v4 + Pinia + Vue Router.

## Scripts

```bash
npm install
npm run dev      # http://localhost:5173
npm run build    # production bundle in dist/
npm run lint     # ESLint (flat config, eslint-plugin-vue)
```

## Environment

Copy `.env.example` to `.env`:

| Variable | Purpose |
| --- | --- |
| `VITE_API_URL` | Backend origin, e.g. `http://localhost:8000` (the `/api/v1` prefix is appended automatically) |
| `VITE_DEMO_CHATBOT_ID` | UUID of the public demo chatbot embedded on the landing page (seeded by `backend/scripts/seed_demo.py`). Empty = the demo shows a setup hint instead |
| `VITE_MAX_UPLOAD_MB` | Client-side upload size check (default 10) |

## Structure

```
src/
  views/            Route pages (Landing, Login, Register, Dashboard, ChatbotDetail, Chat, NotFound, admin/*)
  layouts/          AppLayout (sidebar, breadcrumbs, user menu), AdminLayout
  components/
    chat/           ChatPanel (shared by landing demo, playground and /chat/:id), streaming messages,
                    agent-step timeline, citations, composer, mode toggle
    chatbot/        Detail tabs: Overview, Knowledge base, Playground, Evaluation, API keys, Settings
    dashboard/      Chatbot cards, create dialog, onboarding checklist
    landing/        Marketing sections; metrics read from src/data/metrics.json
    layout/ ui/     App shell pieces and shared primitives (PageHeader, EmptyState, StatusBadge, CodeTabs...)
  composables/      useChat (SSE state machine), useTheme, useHotkey, useOnboarding
  services/         axios client with token refresh, one wrapper per API domain, SSE chat client
  stores/           auth, chatbot (current bot, documents, keys, evals with polling), ui
  utils/            error-to-human-text mapping, markdown (marked + DOMPurify), formatting, validation
```

## Notes

- Chat streams over `fetch` + `ReadableStream` and parses SSE events `step`, `sources`, `token`, `done`, `error`. If the server answers with JSON, the same UI is driven from the JSON body.
- Model output is rendered as Markdown and sanitized with DOMPurify. Inline `[n]` citations become buttons that open the source passage.
- A 429 response shows a friendly message that uses `Retry-After`. The backend must list `Retry-After` in `Access-Control-Expose-Headers` for a cross-origin browser to read it.
- Dark mode uses the class strategy (`html.dark`). Light, dark and system preferences are saved in `localStorage`.
- `src/data/metrics.json` must only contain numbers from real runs. A `null` value renders as an em dash.
