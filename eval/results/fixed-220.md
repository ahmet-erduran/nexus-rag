Dataset `dd12f06bb7546389`: 32 documents, 50 chunks, 82 questions (68 answerable).
Chunking: {'strategy': 'fixed', 'chunk_size': 220, 'chunk_overlap': 40}.
Models: BAAI/bge-small-en-v1.5, cross-encoder/ms-marco-MiniLM-L6-v2 on cpu; Qdrant server; 2026-12-10T22:59:16+00:00.

### Retrieval quality (mean, 95% bootstrap interval)

| Strategy | Recall@5 | Recall@10 | Precision@5 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|
| dense | 0.912 [0.838, 0.971] | 0.956 [0.897, 1.000] | 0.221 [0.194, 0.247] | 0.783 [0.701, 0.859] | 0.819 [0.749, 0.883] |
| hybrid | 0.912 [0.838, 0.971] | 0.956 [0.897, 1.000] | 0.221 [0.197, 0.247] | 0.804 [0.724, 0.876] | 0.838 [0.768, 0.900] |
| hybrid+rerank | 0.941 [0.882, 0.985] | 0.941 [0.882, 0.985] | 0.226 [0.203, 0.250] | 0.895 [0.820, 0.958] | 0.903 [0.832, 0.960] |

### Paired difference to dense retrieval

| Strategy | Recall@5 | MRR@10 | nDCG@10 |
|---|---|---|---|
| hybrid | +0.000 [-0.074, +0.074] | +0.020 [-0.042, +0.078] | +0.019 [-0.034, +0.071] |
| hybrid+rerank | +0.029 [-0.059, +0.118] | +0.112 [+0.024, +0.198] | +0.083 [+0.011, +0.156] |

### MRR@10 by question category

| Strategy | distractor | lexical | multi | semantic |
|---|---|---|---|---|
| dense | 1.000 | 0.595 | 1.000 | 0.757 |
| hybrid | 1.000 | 0.740 | 1.000 | 0.730 |
| hybrid+rerank | 1.000 | 1.000 | 1.000 | 0.790 |

### Retrieval latency (ms)

| Strategy | p50 | p95 |
|---|---|---|
| dense | 26.9 | 32.6 |
| hybrid | 40.8 | 49.7 |
| hybrid+rerank | 983.3 | 1205.4 |

### Evidence gate on the test split

| Strategy | Signal | Threshold | Answerable accepted | Unanswerable refused | Threshold tuned on dev | Balanced accuracy: configured / tuned |
|---|---|---|---|---|---|---|
| dense | dense | 0.500 | 100.0% | 14.3% | 0.575 | 0.571 / 0.509 |
| hybrid | dense | 0.500 | 100.0% | 14.3% | 0.575 | 0.571 / 0.509 |
| hybrid+rerank | dense | 0.500 | 100.0% | 14.3% | 0.575 | 0.571 / 0.509 |

