Dataset `dd12f06bb7546389`: 32 documents, 191 chunks, 82 questions (68 answerable).
Chunking: {'strategy': 'section', 'chunk_size': 220, 'chunk_overlap': 40}.
Models: BAAI/bge-small-en-v1.5, cross-encoder/ms-marco-MiniLM-L6-v2 on cpu; Qdrant embedded; 2026-12-11T13:57:17+00:00.

### Retrieval quality (mean, 95% bootstrap interval)

| Strategy | Recall@5 | Recall@10 | Precision@5 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|
| hybrid+rerank | 0.926 [0.853, 0.985] | 0.956 [0.897, 1.000] | 0.206 [0.185, 0.226] | 0.889 [0.812, 0.953] | 0.905 [0.837, 0.961] |

### MRR@10 by question category

| Strategy | distractor | lexical | multi | semantic |
|---|---|---|---|---|
| hybrid+rerank | 1.000 | 1.000 | 1.000 | 0.777 |

### Retrieval latency (ms)

| Strategy | p50 | p95 |
|---|---|---|
| hybrid+rerank | 875.8 | 1067.9 |

### Evidence gate on the test split

| Strategy | Signal | Threshold | Answerable accepted | Unanswerable refused | Threshold tuned on dev | Balanced accuracy: configured / tuned |
|---|---|---|---|---|---|---|
| hybrid+rerank | dense | 0.500 | 100.0% | 0.0% | 0.650 | 0.500 / 0.446 |

### Answers: ollama / qwen2.5:1.5b

| Measure | Value |
|---|---|
| questions | 82 |
| errors | 0 |
| answerable_answered | 0.882 |
| unanswerable_refused | 0.643 |
| empty_responses | 5 |
| expected_match | 0.735 |
| expected_match_count | 50 |
| answerable_count | 68 |
| unanswerable_count | 14 |
| failures_missing_retrieved_evidence | 4 |
| failures_missing_context_evidence_after_full_retrieval | 0 |
| failures_with_full_context_evidence | 14 |
| answers_with_citation | 0.354 |
| answers_with_invalid_citation | 0.000 |
| labeled_citation_precision | 0.417 |
| labeled_citation_evidence_recall | 0.294 |
| lexical_support | 0.844 |
| question_answer_similarity | 0.788 |
| judge_faithful | n/a |
| judge_relevant | n/a |
| judged | 0 |
| input_tokens_mean | 938.086 |
| output_tokens_mean | 30.728 |
| generation_ms_p50 | 598.480 |
| generation_ms_p95 | 1371.041 |
| first_token_ms_p50 | 362.721 |
| cost_usd_total | 0.000 |

