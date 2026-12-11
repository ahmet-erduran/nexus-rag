Dataset `dd12f06bb7546389`: 32 documents, 50 chunks, 82 questions (68 answerable).
Chunking: {'strategy': 'recursive', 'chunk_size': 220, 'chunk_overlap': 40}.
Models: BAAI/bge-small-en-v1.5, cross-encoder/ms-marco-MiniLM-L6-v2 on cpu; Qdrant server; 2026-12-10T23:02:50+00:00.

### Retrieval quality (mean, 95% bootstrap interval)

| Strategy | Recall@5 | Recall@10 | Precision@5 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|
| dense | 0.912 [0.838, 0.971] | 0.985 [0.956, 1.000] | 0.209 [0.185, 0.229] | 0.802 [0.720, 0.874] | 0.843 [0.775, 0.900] |
| hybrid | 0.926 [0.853, 0.985] | 0.956 [0.897, 1.000] | 0.212 [0.191, 0.232] | 0.838 [0.762, 0.908] | 0.861 [0.794, 0.921] |
| hybrid+rerank | 0.926 [0.853, 0.985] | 0.941 [0.882, 0.985] | 0.212 [0.191, 0.232] | 0.907 [0.838, 0.966] | 0.910 [0.845, 0.969] |

### Paired difference to dense retrieval

| Strategy | Recall@5 | MRR@10 | nDCG@10 |
|---|---|---|---|
| hybrid | +0.015 [-0.059, +0.088] | +0.036 [-0.035, +0.110] | +0.019 [-0.043, +0.084] |
| hybrid+rerank | +0.015 [-0.074, +0.103] | +0.105 [+0.019, +0.193] | +0.067 [-0.009, +0.145] |

### MRR@10 by question category

| Strategy | distractor | lexical | multi | semantic |
|---|---|---|---|---|
| dense | 1.000 | 0.668 | 1.000 | 0.761 |
| hybrid | 1.000 | 0.896 | 1.000 | 0.725 |
| hybrid+rerank | 1.000 | 1.000 | 1.000 | 0.814 |

### Retrieval latency (ms)

| Strategy | p50 | p95 |
|---|---|---|
| dense | 21.1 | 25.3 |
| hybrid | 26.1 | 31.7 |
| hybrid+rerank | 805.2 | 1100.0 |

### Evidence gate on the test split

| Strategy | Signal | Threshold | Answerable accepted | Unanswerable refused | Threshold tuned on dev | Balanced accuracy: configured / tuned |
|---|---|---|---|---|---|---|
| dense | dense | 0.500 | 100.0% | 14.3% | 0.602 | 0.571 / 0.509 |
| hybrid | dense | 0.500 | 100.0% | 14.3% | 0.602 | 0.571 / 0.509 |
| hybrid+rerank | dense | 0.500 | 100.0% | 14.3% | 0.602 | 0.571 / 0.509 |

