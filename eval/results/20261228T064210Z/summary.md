# QuickQ benchmark - 2026-12-28T06:42:10Z

- Questions: 36 ({'single_hop': 23, 'multi_hop': 9, 'unanswerable': 4})
- Judge: `qwen/qwen4-35b-a3b` (nim) via ragas 0.4.4 (PARTIAL: judge quota ran out or metrics skipped)
- Target: `quickq-api-93498541526.asia-south1.run.app`, chatbot `9035ce51-73b6-49f1-a57c-dfc7aae632d2`
- Latency is client-side wall clock (includes network). RAGAS scores cover answerable questions only;
  unanswerable questions are scored by refusal accuracy.

| Variant | Faithfulness | Answer relevancy | Context precision | Context recall | Refusal acc. (unanswerable) | p50 ms | p95 ms | Errors |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| standard | 0.962 | 0.887 | 0.876 | 0.938 | 1.000 | 2,132 | 2,670 | 0 |
| agentic | 1.000 | 0.918 | 0.862 | 1.000 | 1.000 | 6,519 | 14,408 | 0 |

- **standard**: single-hop faithfulness 0.988 / recall 1.000 (n=23); multi-hop faithfulness 0.895 / recall 0.778 (n=9); fallback rate 0.000; avg agent steps 2
- **agentic**: single-hop faithfulness 1.000 / recall 1.000 (n=23); multi-hop faithfulness 1.000 / recall 1.000 (n=2); fallback rate 0.917; avg agent steps 4

## By serving tier

| Variant | Tier | Models | Answers | p50 ms | p95 ms | Scored n | Faithfulness | Answer relevancy | Context precision | Context recall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| standard | primary | openai/gpt-oss-120b | 36 | 2,132 | 2,670 | 32 | 0.962 | 0.887 | 0.876 | 0.938 |
| agentic | primary | openai/gpt-oss-120b | 3 | 2,466 | 2,786 | 3 | 1.000 | 0.889 | 0.833 | 1.000 |
| agentic | groq_fallback | openai/gpt-oss-20b | 10 | 2,825 | 3,257 | 10 | 1.000 | 0.930 | 0.905 | 1.000 |
| agentic | nim | openai/gpt-oss-20b, qwen/qwen4-35b-a3b | 23 | 8,358 | 15,007 | 12 | 1.000 | 0.916 | 0.833 | 1.000 |
