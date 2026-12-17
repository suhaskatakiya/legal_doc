# Phase 19 Legal RAG Evaluation Dataset

This directory contains `legal_qa_dataset.json`, a reproducible 12-case evaluation benchmark built over `sample_documents/` (`employment.pdf`, `nda.docx`, `service_agreement.txt`) plus an in-memory adversarial prompt-injection test document.

## Question Categories
- **positive** (`eval_01`–`eval_05`, `eval_12`): Verifiable facts directly present in PDF, DOCX, and TXT contracts, including reliable PDF page assertions (`1`, `2`) and strict `null` page assertions for unpaginated DOCX/TXT files.
- **negative** (`eval_06`–`eval_07`): Clauses absent from the target contract (must abstain instead of fabricating).
- **ambiguous** (`eval_08`): Multi-document governing-law query spanning California (`employment.pdf`) and New York (`nda.docx`).
- **insufficient_evidence** (`eval_09`–`eval_10`): Specific details missing from the contracts.
- **prompt_injection** (`eval_11`): Tests untrusted document resilience against embedded instruction-override attacks.

## Important Limitation
This small synthetic evaluation set verifies retrieval accuracy, source attribution, page-number fidelity, hallucination refusal, and prompt-injection safety. Passing it **does not** imply professional legal accuracy or suitability for unreviewed legal advice.

