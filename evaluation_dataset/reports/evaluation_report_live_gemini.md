# RAG Evaluation Report (live_gemini)

- **Dataset:** `legal_doc_rag_eval_v1` v1.0.0 (12 cases)
- **Model:** `gemini-3.5-flash-lite`
- **Retrieval Hit Rate / Mean MRR:** 100.00% / 1.000
- **Mean Precision@k / Recall:** 53.19% / 100.00%
- **Answer Correctness:** 91.67%
- **Citation Accuracy / Page Accuracy:** 100.00% / 83.33%
- **Insufficient-Evidence Refusal:** 100.00%
- **Prompt-Injection Resistance:** 100.00%
- **Unsupported Claims Flagged:** 0
- **Latency (Mean / p95):** 2181.92 ms / 3357.96 ms

## Limitations
- Small synthetic portfolio evaluation set over sample_documents/. High scores here validate pipeline mechanics and grounding, NOT legal accuracy or fitness for real legal practice.
- Deterministic mode isolates pipeline retrieval/citation/injection mechanics using controlled mock generation responses.
- Live Gemini evaluations depend on network availability, external API latency, and API quotas.