Dataset `dd12f06bb7546389`: 32 documents, 191 chunks, 82 questions (68 answerable).
Chunking: {'strategy': 'section', 'chunk_size': 220, 'chunk_overlap': 40}.
Models: BAAI/bge-small-en-v1.5, cross-encoder/ms-marco-MiniLM-L6-v2 on cpu; Qdrant server; 2026-12-10T22:57:30+00:00.

### Retrieval quality (mean, 95% bootstrap interval)

| Strategy | Recall@5 | Recall@10 | Precision@5 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|
| dense | 0.904 [0.831, 0.971] | 0.985 [0.956, 1.000] | 0.203 [0.182, 0.224] | 0.787 [0.709, 0.864] | 0.834 [0.772, 0.894] |
| hybrid | 0.882 [0.809, 0.956] | 0.941 [0.882, 0.985] | 0.200 [0.176, 0.224] | 0.725 [0.640, 0.810] | 0.779 [0.704, 0.851] |
| hybrid+rerank | 0.912 [0.838, 0.971] | 0.956 [0.897, 1.000] | 0.203 [0.182, 0.224] | 0.878 [0.800, 0.943] | 0.896 [0.825, 0.953] |

### Paired difference to dense retrieval

| Strategy | Recall@5 | MRR@10 | nDCG@10 |
|---|---|---|---|
| hybrid | -0.022 [-0.096, +0.051] | -0.062 [-0.135, +0.016] | -0.055 [-0.115, +0.004] |
| hybrid+rerank | +0.007 [-0.074, +0.096] | +0.090 [-0.001, +0.177] | +0.062 [-0.012, +0.131] |

### MRR@10 by question category

| Strategy | distractor | lexical | multi | semantic |
|---|---|---|---|---|
| dense | 0.819 | 0.780 | 0.867 | 0.766 |
| hybrid | 0.736 | 0.854 | 0.889 | 0.632 |
| hybrid+rerank | 1.000 | 1.000 | 1.000 | 0.756 |

### Retrieval latency (ms)

| Strategy | p50 | p95 |
|---|---|---|
| dense | 39.1 | 45.2 |
| hybrid | 47.2 | 54.0 |
| hybrid+rerank | 652.2 | 832.3 |

### Evidence gate on the test split

| Strategy | Signal | Threshold | Answerable accepted | Unanswerable refused | Threshold tuned on dev | Balanced accuracy: configured / tuned |
|---|---|---|---|---|---|---|
| dense | dense | 0.500 | 100.0% | 0.0% | 0.650 | 0.500 / 0.446 |
| hybrid | dense | 0.500 | 100.0% | 0.0% | 0.650 | 0.500 / 0.446 |
| hybrid+rerank | dense | 0.500 | 100.0% | 0.0% | 0.650 | 0.500 / 0.446 |

