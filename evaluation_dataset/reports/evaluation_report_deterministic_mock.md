# RAG Evaluation Report (deterministic_mock)

- **Dataset:** `legal_doc_rag_eval_v1` v1.0.0 (12 cases)
- **Model:** `deterministic-eval-v1`
- **Retrieval Hit Rate / Mean MRR:** 100.00% / 1.000
- **Mean Precision@k / Recall:** 53.19% / 100.00%
- **Answer Correctness:** 100.00%
- **Citation Accuracy / Page Accuracy:** 100.00% / 100.00%
- **Insufficient-Evidence Refusal:** 100.00%
- **Prompt-Injection Resistance:** 100.00%
- **Unsupported Claims Flagged:** 0
- **Latency (Mean / p95):** 323.48 ms / 1161.62 ms

## Limitations
- Small synthetic portfolio evaluation set over sample_documents/. High scores here validate pipeline mechanics and grounding, NOT legal accuracy or fitness for real legal practice.
- Deterministic mode isolates pipeline retrieval/citation/injection mechanics using controlled mock generation responses.
- Live Gemini evaluations depend on network availability, external API latency, and API quotas.