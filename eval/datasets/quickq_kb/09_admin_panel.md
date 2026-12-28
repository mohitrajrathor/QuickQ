# Admin Panel

The admin panel gives platform operators a live view of QuickQ and controls for runtime behaviour. It is only available to administrator accounts.

## Becoming an administrator

Signing up never makes an account an administrator, because email addresses are not verified. The operator promotes the first administrator out of band by running `python -m scripts.promote_admin <email>` against the database after that account has registered. An existing administrator can also promote another user from the **Users** page. All admin API endpoints live under `/api/v1/admin` and return HTTP 403 for non-admin accounts.

## Dashboard KPIs

The dashboard (`GET /api/v1/admin/kpis`) can be viewed for the last 24 hours, 7 days or 30 days (`range=24h`, `7d` or `30d`). It shows:

- **Platform totals**: users, active users, chatbots, documents, indexed chunks and all-time queries.
- **Window metrics** for the selected range: number of queries, unique users, average, p50 and p95 latency, error rate, guardrail blocks, LLM fallback rate, rate-limited requests, prompt and completion tokens, and an estimated LLM cost in US dollars.
- **Time series** of queries, errors, blocked requests and p95 latency per time bucket.
- **Breakdowns** of queries by answering mode (standard vs agentic), by channel (web chat vs API) and by LLM provider (Groq vs the NVIDIA NIM backup tier).
- **Top chatbots** by number of queries.
- **Latest evaluation**: the most recent RAGAS scores (faithfulness, answer relevancy, context precision, context recall).

## Users and chatbots

- **Users** (`/admin/users`): search by email, see each user's chatbot and query counts, and activate, deactivate, promote or demote accounts. Administrators cannot demote or deactivate themselves, which prevents locking everyone out.
- **Chatbots** (`/admin/chatbots`): search all chatbots across tenants with owner email, access type, document and query counts, and deactivate a chatbot that violates policy.

## Platform settings

The **Settings** page (`GET` and `PUT /api/v1/admin/settings`) changes behaviour at runtime without a redeploy. Changes take effect within about 30 seconds because settings are cached briefly.

| Setting | What it controls | Default |
| --- | --- | --- |
| `llm_primary_model` / `llm_fallback_model` | Groq models used for answers | `openai/gpt-oss-120b` / `openai/gpt-oss-20b` |
| `fallback_enabled` | Whether failed primary-model calls are retried on the fallback model | on |
| `nim_fallback_enabled` | Whether a slow NVIDIA NIM model is tried as a last resort when both Groq models fail | on |
| `nim_model` | NVIDIA NIM model used for that last-resort tier | `qwen/qwen4-35b-a3b` |
| `rate_limit_per_minute` | Chat requests allowed per caller per minute (1 to 10000) | 30 |
| `guardrails_enabled` | Master switch for toxicity guardrails | on |
| `toxicity_threshold` | Score at or above which content is blocked (0.05 to 1.0) | 0.7 |
| `prompt_injection_enabled` | Screening of user messages for injection attempts | on |
| `default_rag_mode` | `standard` or `agentic` when a request does not specify a mode | `standard` |
| `agentic_enabled` | Whether agentic mode can be used at all | on |
| `agentic_max_steps` | Upper limit on agent reasoning steps per question (1 to 8) | 3 |
| `top_k` | Number of chunks passed to the LLM (1 to 20) | 5 |
| `hybrid_search_enabled` | Combine keyword and vector search | on |
| `rerank_enabled` | Cross-encoder reranking of retrieved chunks | on |
| `signups_enabled` | Whether new accounts can register | on |
| `maintenance_mode` | Pause chat traffic during maintenance | off |
| `max_documents_per_chatbot` | Document limit per chatbot (1 to 1000) | 50 |

Updates are partial (send only the fields you want to change) and validated, so out-of-range values are rejected.

## Query logs and audit logs

- **Query logs** (`/admin/query-logs`) list every chat request with time, chatbot, channel, mode, status (`ok`, `blocked_input`, `blocked_output`, `error` or `rate_limited`), latency, model, provider (`groq` or `nim`), whether the fallback was used, and the guardrail reason. They can be filtered by status and mode.
- **Audit logs** (`/admin/audit-logs`) record administrative actions, such as settings changes and user or chatbot changes, with the acting admin's email, the target and the details of the change.

## System health

The **System** page (`GET /api/v1/admin/system`) reports the status of the database, Redis, the Celery worker, the LLM provider (Groq) and the NVIDIA NIM backup. Each LLM entry shows `unconfigured` when its API key is not set. It also shows the application version and environment.
