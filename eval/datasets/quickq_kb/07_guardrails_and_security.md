# Guardrails and Security

QuickQ protects end users, chatbot owners and the platform with layered guardrails and standard security practices.

## Guardrails on every chat request

### Input guardrails

Before any retrieval or LLM call, the user's message is checked in two ways:

1. **Toxicity classification.** The message is scored by `unitary/toxic-bert`, a HuggingFace classifier that runs locally inside the QuickQ backend. If the toxicity score reaches the `toxicity_threshold` (default 0.7), the request is blocked.
2. **Prompt-injection detection.** When `prompt_injection_enabled` is on, the message is screened for common jailbreak and injection patterns such as "ignore all previous instructions" or attempts to reveal the system prompt.

A blocked input never reaches the LLM, so it costs no LLM tokens. The response has `blocked: true` and a polite message asking the user to rephrase.

### Output guardrail

After the LLM writes an answer, the answer itself is classified for toxicity and checked for system-prompt leakage (a secret marker embedded in the system prompt, or long passages copied from it). If either check fails, the answer is replaced with a safety message and `blocked` is set to `true`.

### Grounding rules

The system prompt tells the model to answer only from the retrieved context, to cite sources with bracketed numbers, and to say it does not know when the context does not contain the answer. This reduces hallucinations and makes every claim traceable to a source.

### Monitoring guardrails

Every blocked request is recorded in the query logs with the status `blocked_input` or `blocked_output` and a `guardrail_reason`. Administrators see the number of guardrail blocks on the KPI dashboard, and Prometheus exposes the counter `quickq_guardrail_blocks_total` labelled by stage. Administrators can tune `guardrails_enabled`, `toxicity_threshold` and `prompt_injection_enabled` from the admin settings page; every change is written to the audit log.

## Account and credential security

- **Passwords** are hashed with bcrypt and never stored or logged in plain text.
- **API keys** are random `sk_` keys shown only once and stored as SHA-256 hashes.
- **Sessions** use short-lived JWT access tokens (30 minutes) and refresh tokens (7 days).
- **Admin access** is never granted at sign-up. The operator promotes an existing account with `python -m scripts.promote_admin <email>`, and admins can promote others from the Users page. Admin endpoints return HTTP 403 for everyone else, and an admin cannot demote or deactivate their own account.

## Tenant isolation

Each chatbot's chunks are tagged with its `chatbot_id`, and every retrieval is filtered by that ID, so one chatbot can never cite another chatbot's documents. Management endpoints verify that the chatbot belongs to the signed-in user and return 404 otherwise, which also avoids revealing whether another user's chatbot exists.

## Abuse protection

- **Rate limiting** on chat endpoints, keyed by API key, user or IP address, returning HTTP 429 with a `Retry-After` header when exceeded.
- **Input limits**: chat messages are limited to 4000 characters and conversation history to 10 turns.
- **Maintenance mode**: administrators can switch on `maintenance_mode` to pause chat traffic during upgrades or incidents; non-admin chat requests receive HTTP 503 with `Retry-After: 300`.
- **Sign-up control**: `signups_enabled` lets administrators close registration.
- **Deactivation**: administrators can deactivate abusive users or chatbots from the admin panel.

## Data handling

- Embeddings (`BAAI/bge-small-en-v1.5`) and the toxicity classifier run locally, so whole documents are never sent to a third-party embedding service.
- Only the user's question, recent history and the retrieved chunks are sent to the LLM provider (Groq, or NVIDIA NIM when the last-resort backup answers) when generating an answer.
- Secrets such as `GROQ_API_KEY`, `NIM_API_KEY` and `SECRET_KEY` are read from environment variables and are never written to logs.
- CORS origins are restricted to the configured frontend URLs.

## Observability

Each request receives a request ID, returned in the `X-Request-ID` header and included in the structured JSON logs. Quote this ID when reporting a problem so it can be traced end to end.
