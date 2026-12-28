# FAQ and Troubleshooting

## Frequently asked questions

**Is QuickQ free?**
QuickQ is an open-source project under the MIT License. You can self-host it with Docker Compose at no cost; you only need your own Groq API key for the LLM. The public demo is a showcase and has no paid plans.

**Which LLM does QuickQ use?**
Groq-hosted open-weight models: `openai/gpt-oss-120b` as the primary model and `openai/gpt-oss-20b` as the automatic fallback. If both Groq models are unavailable, a slower NVIDIA NIM model, `qwen/qwen4-35b-a3b`, answers as a last resort.

**Does QuickQ train models on my documents?**
No. Documents are chunked and embedded for retrieval only. Passages are sent to the LLM at question time to generate an answer.

**Does the chatbot remember previous conversations?**
A request can include up to 10 previous turns in the `history` field so follow-up questions make sense. QuickQ does not store conversation memory between separate sessions on the server.

**How many chatbots can I create?**
You can create several chatbots per account. Each has its own documents and settings, and all of them share your account's storage quota (25 MB by default).

**Can I embed QuickQ in my website?**
Yes. Link to or embed the hosted chat page `/chat/{chatbot_id}`, or call the REST API from your backend with an API key. Never put an API key in browser-side code; use the public web chat for browser access instead.

**What languages are supported?**
The embedding model `BAAI/bge-small-en-v1.5` and the toxicity classifier are English models, so QuickQ works best with English documents and questions.

## Troubleshooting

### A document is stuck in `pending`

Ingestion runs on the Celery worker. If documents never leave `pending`, the worker is probably not running or cannot reach Redis. Check the worker logs and the **System** page in the admin panel, where the worker status should be `ok`.

### A document shows `failed`

Read the error message next to the document. The most common causes are:

- A scanned or image-only PDF with no text layer. Run OCR first or upload a text version.
- A web page that could not be downloaded or that blocks automated access.
- An unsupported file type; only PDF, DOCX, TXT and Markdown uploads are accepted.

### The chatbot says it does not know

The answer is only generated from retrieved passages. Check that:

1. The relevant documents have the status `ready`.
2. The information is actually written in the documents, not only shown in images.
3. The question uses wording similar to the documents. Try rephrasing, or use agentic mode, which rewrites weak queries and searches several times.

### HTTP 401 from the chat API

The API key is missing, mistyped or revoked. Send it in the `X-API-Key` header. If the key was lost, create a new one, because QuickQ only stores a hash.

### HTTP 403 from the web chat

The chatbot is restricted and the signed-in user's email is not in its allowed list. Ask the chatbot owner to add your email address. (A deactivated chatbot returns HTTP 404 "Chatbot not found or inactive" instead.)

### HTTP 503 Service Unavailable

Either an administrator has switched on maintenance mode (the response includes `Retry-After: 300`), or the language model providers are temporarily unavailable even after trying the Groq fallback model and the NVIDIA NIM backup. Wait and retry.

### HTTP 429 Too Many Requests

You exceeded the per-minute rate limit. Wait for the number of seconds in the `Retry-After` header and retry with exponential backoff. The `X-RateLimit-Remaining` header shows how many requests are left in the current window.

### Answers say `fallback_used: true`

The primary model failed or was rate limited by the provider, so QuickQ answered with the fallback model `openai/gpt-oss-20b`. Answers are still grounded, but may be less detailed. Frequent fallbacks usually mean the Groq quota is exhausted.

### An answer shows a "slow fallback" badge or took much longer

Both Groq models were unavailable (usually because the daily Groq quota is used up), so the answer came from the NVIDIA NIM backup model `qwen/qwen4-35b-a3b`. The response has `provider: "nim"`. NIM can take 5 to 30 seconds before the first word appears; while waiting, the chat window says "Primary models are busy - using a slower backup model...".

### A message was blocked

The message, or the generated answer, was flagged by the toxicity guardrail or the prompt-injection filter. Rephrase the question without offensive language or instructions aimed at the assistant itself.

### Reporting a problem

Include the `X-Request-ID` value from the response headers. Operators can use it to find the exact request in the structured logs.
