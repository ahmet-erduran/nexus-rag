Dataset `7be3be0e99f51347`: 4 documents, 8 chunks, 11 questions (8 answerable).
Chunking: {'strategy': 'section', 'chunk_size': 220, 'chunk_overlap': 40}.
Models: BAAI/bge-small-en-v1.5, cross-encoder/ms-marco-MiniLM-L6-v2 on cpu; Qdrant embedded; 2026-12-11T13:55:03+00:00.

### Retrieval quality (mean, 95% bootstrap interval)

| Strategy | Recall@5 | Recall@10 | Precision@5 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|
| dense | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.250 [0.200, 0.300] | 0.838 [0.637, 1.000] | 0.867 [0.714, 0.990] |
| bm25 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.250 [0.200, 0.300] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| hybrid | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.250 [0.200, 0.300] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| dense+rerank | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.250 [0.200, 0.300] | 1.000 [1.000, 1.000] | 0.975 [0.939, 1.000] |
| bm25+rerank | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.250 [0.200, 0.300] | 1.000 [1.000, 1.000] | 0.985 [0.954, 1.000] |
| hybrid+rerank | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.250 [0.200, 0.300] | 1.000 [1.000, 1.000] | 0.975 [0.939, 1.000] |

### Paired difference to dense retrieval

| Strategy | Recall@5 | MRR@10 | nDCG@10 |
|---|---|---|---|
| bm25 | +0.000 [+0.000, +0.000] | +0.163 [+0.000, +0.363] | +0.133 [+0.010, +0.286] |
| hybrid | +0.000 [+0.000, +0.000] | +0.163 [+0.000, +0.363] | +0.133 [+0.010, +0.286] |
| dense+rerank | +0.000 [+0.000, +0.000] | +0.163 [+0.000, +0.363] | +0.107 [-0.026, +0.271] |
| bm25+rerank | +0.000 [+0.000, +0.000] | +0.163 [+0.000, +0.363] | +0.117 [-0.011, +0.276] |
| hybrid+rerank | +0.000 [+0.000, +0.000] | +0.163 [+0.000, +0.363] | +0.107 [-0.026, +0.271] |

### MRR@10 by question category

| Strategy | distractor | lexical | multi | semantic |
|---|---|---|---|---|
| dense | 1.000 | 1.000 | 1.000 | 0.350 |
| bm25 | 1.000 | 1.000 | 1.000 | 1.000 |
| hybrid | 1.000 | 1.000 | 1.000 | 1.000 |
| dense+rerank | 1.000 | 1.000 | 1.000 | 1.000 |
| bm25+rerank | 1.000 | 1.000 | 1.000 | 1.000 |
| hybrid+rerank | 1.000 | 1.000 | 1.000 | 1.000 |

### Retrieval latency (ms)

| Strategy | p50 | p95 |
|---|---|---|
| dense | 31.4 | 44.3 |
| bm25 | 1.0 | 1.4 |
| hybrid | 37.5 | 49.0 |
| dense+rerank | 177.7 | 222.1 |
| bm25+rerank | 60.1 | 115.8 |
| hybrid+rerank | 182.3 | 215.0 |

### Evidence gate on the test split

| Strategy | Signal | Threshold | Answerable accepted | Unanswerable refused | Threshold tuned on dev | Balanced accuracy: configured / tuned |
|---|---|---|---|---|---|---|
| dense | dense | 0.500 | 100.0% | 0.0% | 0.714 | 0.500 / 0.375 |
| bm25 | term_coverage | 0.100 | 100.0% | 50.0% | 0.617 | 0.750 / 0.625 |
| hybrid | dense | 0.500 | 100.0% | 0.0% | 0.714 | 0.500 / 0.375 |
| dense+rerank | dense | 0.500 | 100.0% | 0.0% | 0.714 | 0.500 / 0.375 |
| bm25+rerank | term_coverage | 0.100 | 100.0% | 50.0% | 0.617 | 0.750 / 0.625 |
| hybrid+rerank | dense | 0.500 | 100.0% | 0.0% | 0.714 | 0.500 / 0.375 |

