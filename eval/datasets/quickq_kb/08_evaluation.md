# Evaluating Chatbot Quality with RAGAS

QuickQ can measure how well a chatbot answers questions using RAGAS, an open-source framework for evaluating Retrieval-Augmented Generation systems. Evaluation helps you catch missing documents, poor instructions or retrieval problems before your users do.

## Preparing a test set

Create a CSV file with two required columns:

- `question`: a question a real user might ask.
- `ground_truth`: the correct reference answer, written by someone who knows the material.

Column names are case-insensitive. For the reference column, QuickQ also accepts `groundtruth`, `target` or `reference`. Rows with an empty question or an empty reference are skipped. A file without both columns is rejected with HTTP 400 "CSV must contain 'question' and 'ground_truth' columns".

```csv
question,ground_truth
What file types can I upload?,"PDF, DOCX, TXT and Markdown files, plus web page URLs."
How long is an access token valid?,Access tokens expire after 30 minutes.
```

Aim for 20 to 50 questions that cover your most important topics, and include a few questions your documents cannot answer to check that the chatbot admits it does not know.

## Running an evaluation

Upload the CSV in the chatbot's **Evaluation** tab, or call `POST /api/v1/chatbots/{chatbot_id}/eval` with the file in a multipart `file` field. The run is created with status `pending` and processed in the background by a Celery worker. Its status then moves to `running` and finally `complete` or `failed`. The dashboard polls the run until it finishes.

For every question, QuickQ runs the chatbot's real RAG pipeline, records the generated answer and the retrieved contexts, and then scores the result with an LLM judge.

## The four metrics

All scores are between 0 and 1, where higher is better.

| Metric | Question it answers | Needs reference answer? |
| --- | --- | --- |
| **Faithfulness** | Are the claims in the answer supported by the retrieved context? Low scores indicate hallucination. | No |
| **Answer relevancy** | Does the answer actually address the question that was asked? | No |
| **Context precision** | Are the relevant chunks ranked near the top of the retrieved context? | Yes |
| **Context recall** | Does the retrieved context contain all the information in the reference answer? | Yes |

Faithfulness splits the answer into individual claims and checks each one against the context. Answer relevancy generates questions from the answer and measures their embedding similarity to the original question. Context precision and context recall compare the retrieved chunks with the reference answer.

## How QuickQ runs the judge

- The judge LLM runs on NVIDIA NIM by default (`qwen/qwen4-35b-a3b`, setting `EVAL_NIM_JUDGE_MODEL`), so judging does not use the Groq quota needed for chat. Set `EVAL_JUDGE_PROVIDER=groq` to judge with a Groq model instead (`qwen/qwen3.8-27b` by default, setting `EVAL_JUDGE_MODEL`).
- Embeddings for answer relevancy use the same local `BAAI/bge-small-en-v1.5` model as retrieval.
- Requests to the judge are throttled to stay within provider rate limits and are retried with backoff when the provider returns HTTP 429.
- Each run records the judge provider, the judge model and the RAGAS version used, so results stay comparable over time.

## Reading the results

The run detail endpoint `GET /api/v1/chatbots/{chatbot_id}/eval/{run_id}` returns the average of each metric and the per-question scores, including the generated answer.

- **Low context recall**: the knowledge base is missing information, or chunks are hard to find. Add or restructure documents.
- **Low context precision**: irrelevant chunks are being retrieved. Try enabling reranking.
- **Low faithfulness**: the model is adding information not present in the context. Tighten the chatbot's instructions.
- **Low answer relevancy**: answers drift off-topic or are evasive.

Multi-part questions often score better in agentic mode, because the agent retrieves evidence for each part separately.

## Benchmarks for the QuickQ Assistant

The QuickQ repository contains a public benchmark for the QuickQ Assistant demo chatbot: a test set of about 30 questions (single-hop, multi-hop and unanswerable) and a benchmark script that runs every question through the live chat API in both standard and agentic mode. It reports the four RAGAS scores, p50 and p95 latency, and refusal accuracy on unanswerable questions. Published numbers always come from a real run and include the date they were measured.
