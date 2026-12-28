# Standard Mode vs Agentic Mode

QuickQ can answer a question in two ways. Both use the same knowledge base, guardrails and citation format; they differ in how much retrieval work happens before the answer is written.

## Standard mode

Standard mode is a single-pass RAG pipeline:

1. The input guardrails check the message for toxicity and prompt injection.
2. The question is used for one hybrid retrieval (dense vector search plus keyword search, fused with Reciprocal Rank Fusion, optionally reranked).
3. The top `top_k` chunks are numbered and placed in the prompt together with the chatbot's instructions.
4. The LLM writes one answer with inline citations such as [1] and [2].
5. The output guardrail checks the answer before it is returned.

Standard mode makes exactly one LLM call to generate the answer, so it is the fastest and cheapest option. (When the request includes conversation history, one extra short call first rewrites the follow-up into a standalone search question.) It works best for direct questions whose answer lives in one place, such as "What file types can I upload?".

## Agentic mode

Agentic mode wraps retrieval in a small reasoning loop. The agent can take these step types, which are returned in the `steps` field (or streamed as `step` events):

| Step | What happens |
| --- | --- |
| `plan` | The agent breaks the question into sub-questions or search queries. |
| `search` | It runs a retrieval for one query and adds new chunks to its evidence. |
| `rewrite` | It rephrases a query that returned weak results. |
| `reflect` | It checks whether the evidence gathered so far is enough to answer every part of the question. |
| `answer` | It writes the final, cited answer from all the collected evidence. |

The loop stops when the agent decides it has enough evidence or when it reaches the `agentic_max_steps` limit set by the platform administrator (3 by default). Evidence from all searches is de-duplicated and numbered, so citations in the final answer still match the `sources` list.

Agentic mode is designed for multi-hop questions that need facts from two or more documents, for example "Which HTTP status does a restricted chatbot return to a user who is not on the allowed list, and which header tells a rate-limited client when to retry?". A single retrieval for such a question often finds only one half of the answer.

## Trade-offs

| | Standard | Agentic |
| --- | --- | --- |
| LLM calls per question | 1 | Several (planning, reflection and the final answer) |
| Latency | Lower | Higher; grows with the number of steps |
| Token usage | Lower | Higher |
| Best for | Direct, single-topic questions | Multi-part and comparison questions spanning several documents |
| Transparency | Sources only | Sources plus a visible step trace |

## Choosing a mode

- Send `"mode": "standard"` or `"mode": "agentic"` in the chat request body.
- When `mode` is omitted, the platform default `default_rag_mode` is used (set by the administrator).
- The administrator can turn agentic mode off for the whole platform with `agentic_enabled`. The chat widget reads this flag from `GET /api/v1/chat/web/{chatbot_id}/info` and hides the mode toggle when agentic mode is unavailable.

## LLM models and fallback

Both modes use Groq. The primary model is `openai/gpt-oss-120b`. If a call to the primary model fails, times out or is rate limited by the provider, QuickQ retries the same call with the fallback model `openai/gpt-oss-20b`, as long as `fallback_enabled` is on. The response reports which model produced the answer in `model` and sets `fallback_used` to `true` when the fallback was needed. Administrators can see the fallback rate on the admin KPI dashboard.

If both Groq models fail as well, QuickQ makes one last attempt with an NVIDIA NIM model (`qwen/qwen4-35b-a3b` by default, setting `nim_model`), as long as `nim_fallback_enabled` is on. NIM is much slower (5 to 30 seconds before the first token), so it is never tried first. Answers from this tier report `provider: "nim"` and `fallback_used: true`, and the chat window shows a "slow fallback" badge. Agentic mode works on NIM too, because the NIM model supports tool calling.

## Retrieval settings that affect both modes

These platform settings are controlled by administrators:

- `top_k`: number of chunks passed to the LLM (default 5).
- `hybrid_search_enabled`: combine keyword search with vector search. When off, only dense vector search is used.
- `rerank_enabled`: reorder candidates with a cross-encoder reranker before selecting the top chunks.
