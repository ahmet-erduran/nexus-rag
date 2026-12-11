Dataset `dd12f06bb7546389`: 32 documents, 50 chunks, 82 questions (68 answerable).
Chunking: {'strategy': 'sentence', 'chunk_size': 220, 'chunk_overlap': 40}.
Models: BAAI/bge-small-en-v1.5, cross-encoder/ms-marco-MiniLM-L6-v2 on cpu; Qdrant server; 2026-12-10T23:01:22+00:00.

### Retrieval quality (mean, 95% bootstrap interval)

| Strategy | Recall@5 | Recall@10 | Precision@5 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|
| dense | 0.897 [0.824, 0.956] | 0.956 [0.897, 1.000] | 0.215 [0.188, 0.241] | 0.776 [0.691, 0.853] | 0.819 [0.746, 0.882] |
| hybrid | 0.926 [0.853, 0.985] | 0.956 [0.897, 1.000] | 0.221 [0.197, 0.244] | 0.825 [0.749, 0.894] | 0.855 [0.786, 0.915] |
| hybrid+rerank | 0.971 [0.926, 1.000] | 0.971 [0.926, 1.000] | 0.226 [0.206, 0.247] | 0.918 [0.854, 0.971] | 0.924 [0.868, 0.970] |

### Paired difference to dense retrieval

| Strategy | Recall@5 | MRR@10 | nDCG@10 |
|---|---|---|---|
| hybrid | +0.029 [-0.059, +0.118] | +0.049 [-0.017, +0.122] | +0.036 [-0.027, +0.105] |
| hybrid+rerank | +0.074 [+0.000, +0.147] | +0.142 [+0.063, +0.227] | +0.105 [+0.034, +0.182] |

### MRR@10 by question category

| Strategy | distractor | lexical | multi | semantic |
|---|---|---|---|---|
| dense | 1.000 | 0.592 | 1.000 | 0.743 |
| hybrid | 1.000 | 0.833 | 1.000 | 0.728 |
| hybrid+rerank | 1.000 | 1.000 | 1.000 | 0.836 |

### Retrieval latency (ms)

| Strategy | p50 | p95 |
|---|---|---|
| dense | 21.9 | 26.3 |
| hybrid | 28.2 | 32.7 |
| hybrid+rerank | 677.4 | 851.9 |

### Evidence gate on the test split

| Strategy | Signal | Threshold | Answerable accepted | Unanswerable refused | Threshold tuned on dev | Balanced accuracy: configured / tuned |
|---|---|---|---|---|---|---|
| dense | dense | 0.500 | 100.0% | 14.3% | 0.586 | 0.571 / 0.509 |
| hybrid | dense | 0.500 | 100.0% | 14.3% | 0.586 | 0.571 / 0.509 |
| hybrid+rerank | dense | 0.500 | 100.0% | 14.3% | 0.586 | 0.571 / 0.509 |

