Dataset `dd12f06bb7546389`: 32 documents, 191 chunks, 82 questions (68 answerable).
Chunking: {'strategy': 'section', 'chunk_size': 220, 'chunk_overlap': 40}.
Models: BAAI/bge-small-en-v1.5, cross-encoder/ms-marco-MiniLM-L6-v2 on cpu; Qdrant server; 2026-12-11T00:11:38+00:00.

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
| hybrid+rerank | 335.9 | 608.2 |

### Evidence gate on the test split

| Strategy | Signal | Threshold | Answerable accepted | Unanswerable refused | Threshold tuned on dev | Balanced accuracy: configured / tuned |
|---|---|---|---|---|---|---|
| hybrid+rerank | dense | 0.500 | 100.0% | 0.0% | 0.650 | 0.500 / 0.446 |

### Answers: ollama / qwen2.5:1.5b

| Measure | Value |
|---|---|
| questions | 82 |
| errors | 0 |
| answerable_answered | 0.985 |
| unanswerable_refused | 0.286 |
| correct | 0.706 |
| answers_with_citation | 0.935 |
| answers_with_invalid_citation | 0.000 |
| lexical_support | 0.681 |
| question_answer_similarity | 0.756 |
| judge_faithful | n/a |
| judge_relevant | n/a |
| judged | 0 |
| input_tokens_mean | 999.407 |
| output_tokens_mean | 26.481 |
| generation_ms_p50 | 5368.603 |
| generation_ms_p95 | 9515.152 |
| first_token_ms_p50 | 4437.266 |
| cost_usd_total | 0.000 |

