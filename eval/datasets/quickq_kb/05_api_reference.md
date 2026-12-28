# API Reference, Authentication and Rate Limits

All QuickQ endpoints are served under the `/api/v1` prefix. Request and response bodies are JSON unless noted. Interactive documentation (Swagger UI) is available at `/docs` on the backend.

## Authentication

QuickQ uses two kinds of credentials.

### 1. User tokens (JWT) for the dashboard and management API

- `POST /api/v1/auth/register` with `{"email": "...", "password": "..."}` creates an account and returns tokens (HTTP 201).
- `POST /api/v1/auth/login` with the same body returns `access_token`, `refresh_token` and `token_type: "bearer"`.
- `GET /api/v1/auth/me` returns the signed-in user: `id`, `email`, `is_active`, `is_admin`, `created_at`.

Send the access token as `Authorization: Bearer <access_token>`. Access tokens expire after 30 minutes; refresh tokens are valid for 7 days. Tokens are signed JWTs (HS256). A deactivated account cannot sign in and receives HTTP 403 "User account is deactivated".

### 2. API keys for server-to-server chat

API keys are created per chatbot:

- `POST /api/v1/chatbots/{chatbot_id}/keys` with `{"key_name": "production"}` creates a key.
- `GET /api/v1/chatbots/{chatbot_id}/keys` lists keys (without their secret values), including `last_used_at`.
- `DELETE /api/v1/chatbots/{chatbot_id}/keys/{key_id}` revokes a key.

Keys look like `sk_` followed by 48 hexadecimal characters. The plaintext key is returned **only once**, in the creation response. QuickQ stores only a SHA-256 hash of the key, so a lost key cannot be recovered; create a new one and revoke the old one. A key only works for the chatbot it was created for; using it with a different chatbot ID returns HTTP 403 "API key does not belong to this chatbot". The key can be sent as `X-API-Key: sk_...` (recommended) or as `Authorization: Bearer sk_...`.

## Management endpoints (Bearer token)

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/chatbots` | List your chatbots |
| `POST` | `/api/v1/chatbots` | Create a chatbot |
| `GET` / `PUT` / `DELETE` | `/api/v1/chatbots/{id}` | Read, update or delete a chatbot |
| `POST` | `/api/v1/chatbots/{id}/documents` | Upload a file or URL (multipart form) |
| `GET` | `/api/v1/chatbots/{id}/documents` | List documents and their statuses |
| `DELETE` | `/api/v1/chatbots/{id}/documents/{doc_id}` | Delete a document and its chunks |
| `POST` | `/api/v1/chatbots/{id}/eval` | Start a RAGAS evaluation from a CSV file |
| `GET` | `/api/v1/chatbots/{id}/eval` | List evaluation runs |
| `GET` | `/api/v1/chatbots/{id}/eval/{run_id}` | Evaluation run detail with per-question scores |

## Chat endpoints

| Method | Path | Auth |
| --- | --- | --- |
| `POST` | `/api/v1/chat/{chatbot_id}` | API key in the `X-API-Key` header |
| `POST` | `/api/v1/chat/web/{chatbot_id}` | None for public chatbots; Bearer token for restricted chatbots |
| `GET` | `/api/v1/chat/web/{chatbot_id}/info` | None; returns `id`, `name`, `access_type`, `agentic_enabled`, `welcome_message` |

### Request body

```json
{
  "message": "How do I create an API key?",
  "mode": "standard",
  "history": [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello!"}],
  "stream": false
}
```

- `message` is required and must be 1 to 4000 characters.
- `mode` is `standard` or `agentic`. When omitted, the platform default (`default_rag_mode`) is used.
- `history` is optional and is limited to the last 10 turns.
- `stream` switches to Server-Sent Events.

### Response body (non-streaming)

```json
{
  "answer": "Open the API keys tab and choose Create key [1].",
  "sources": [{"id": "...", "content": "...", "source": "05_api_reference.md", "page": null, "score": 0.83}],
  "mode": "standard",
  "model": "openai/gpt-oss-120b",
  "provider": "groq",
  "fallback_used": false,
  "latency_ms": 812.4,
  "steps": [],
  "blocked": false
}
```

Citation numbers in `answer` match the order of `sources`. `blocked` is `true` when a guardrail stopped the request or the answer. `provider` is `groq` normally and `nim` when the slow NVIDIA NIM backup answered because both Groq models failed. `steps` lists the agent's steps (`plan`, `search`, `rewrite`, `reflect`, `answer`) in agentic mode.

### Streaming

With `"stream": true` the response is `text/event-stream` with these events, in order: `step` (agentic progress, `{type, detail}`), `sources` (the list of sources), many `token` events (`{"t": "..."}` text fragments), and a final `done` event with `mode`, `model`, `provider`, `fallback_used`, `latency_ms` and `blocked`. If something fails mid-stream, an `error` event with a `message` is sent.

### Example

```bash
curl -X POST https://api.example.com/api/v1/chat/$CHATBOT_ID \
  -H "X-API-Key: $QUICKQ_API_KEY" -H "Content-Type: application/json" \
  -d '{"message": "What file types can I upload?"}'
```

## Rate limits

Chat endpoints are rate limited per caller. The caller is identified by API key when one is used, otherwise by the signed-in user, otherwise by client IP address. The limit is a number of requests per minute set by the platform administrator (`rate_limit_per_minute`, 30 per minute by default).

Every rate-limited response includes `X-RateLimit-Limit` (the per-minute limit) and `X-RateLimit-Remaining` (requests left in the current window). When the limit is exceeded, QuickQ returns **HTTP 429 Too Many Requests** with a `Retry-After` header giving the number of seconds to wait. Clients should wait at least that long before retrying, ideally with exponential backoff.

If the rate-limit store (Redis) is temporarily unavailable, QuickQ fails open: requests are allowed and a warning is logged, so an infrastructure hiccup does not take chat offline.

## Error codes

| Status | Meaning |
| --- | --- |
| 400 | Invalid input, unsupported file type, storage or document limit exceeded |
| 401 | Missing or invalid token or API key |
| 403 | Not allowed: email not on a restricted chatbot's allowed list, API key used for a different chatbot, deactivated user, or non-admin calling an admin endpoint |
| 413 | Uploaded file is larger than the per-file limit (10 MB by default) |
| 404 | Chatbot, document or evaluation run not found; also returned for inactive chatbots and for chatbots you do not own |
| 422 | Request body failed validation, for example an empty message or one longer than 4000 characters |
| 429 | Rate limit exceeded; see `Retry-After` |
| 503 | Maintenance mode is on (with `Retry-After: 300`), or the language model is temporarily unavailable |

## Health and monitoring endpoints

- `GET /health`: liveness check; returns 200 when the API process is up.
- `GET /ready`: readiness check; verifies the database and Redis connections.
- `GET /metrics`: Prometheus metrics, such as `quickq_http_requests_total`, `quickq_rag_queries_total` and `quickq_rag_latency_seconds`.
