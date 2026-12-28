# Judge calibration: local qwen3.5:4b (Ollama) vs NVIDIA NIM qwen/qwen4-35b-a3b

Both judges scored the SAME 64 answerable production answers (run `20261228T064210Z`, 32 questions × standard/agentic)
with RAGAS 0.4.4. Local judge ran on an RTX 2050 (4 GB VRAM) via Ollama's OpenAI-compatible API, thinking off.
Pairs exclude samples where either judge failed to return a value.

| Metric | n | 35B mean | 4B mean | bias (4B−35B) | MAE | within ±0.1 |
| --- | --- | --- | --- | --- | --- | --- |
| faithfulness | 58 | 0.977 | 0.953 | −0.024 | 0.047 | 86% |
| answer_relevancy | 59 | 0.901 | 0.863 | −0.039 | 0.052 | 86% |
| context_precision | 57 | 0.870 | 0.765 | −0.104 | 0.113 | 70% |
| context_recall | 49 | 0.959 | 0.946 | −0.014 | 0.075 | 88% |

4B output-parse failures: 10 / 256 metric values (4%); 35B: 0 parse failures (only network/rate-limit errors).

**Conclusion:** the 4B is a usable free local judge for faithfulness, answer relevancy and context recall
(MAE ≤ 0.075, slightly stricter than the 35B, never more lenient). It under-scores context precision by ~0.10,
so official numbers use the 35B NIM judge. Sources: `score_qwen3.5-4b_stdout.txt`, `qwen3.5-4b_results/`,
`../raw/score_resume_nim_stdout.txt`. Computed 2026-12-28 with the NIM run at 61/64 samples.
