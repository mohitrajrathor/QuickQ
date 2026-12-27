# QuickQ benchmark - 2026-12-27T18:29:13Z

- Questions: 10 ({'single_hop': 5, 'multi_hop': 3, 'unanswerable': 2})
- Judge: `qwen/qwen3.8-27b` via ragas 0.4.4
- Target: `quickq-api-93498541526.asia-south1.run.app`, chatbot `9035ce51-73b6-49f1-a57c-dfc7aae632d2`
- Latency is client-side wall clock (includes network). RAGAS scores cover answerable questions only;
  unanswerable questions are scored by refusal accuracy.

| Variant | Faithfulness | Answer relevancy | Context precision | Context recall | Refusal acc. (unanswerable) | p50 ms | p95 ms | Errors |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| standard | 0.986 | - | - | 0.938 | 1.000 | 2,243 | 5,627 | 0 |
| agentic | 0.975 | - | - | 0.938 | 1.000 | 3,078 | 3,681 | 0 |

- **standard**: single-hop faithfulness 1.000 / recall 1.000 (n=5); multi-hop faithfulness 0.963 / recall 0.833 (n=3); fallback rate 0.000; avg agent steps 2
- **agentic**: single-hop faithfulness 1.000 / recall 1.000 (n=5); multi-hop faithfulness 0.933 / recall 0.833 (n=3); fallback rate 0.000; avg agent steps 4
