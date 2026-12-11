Dataset `dd12f06bb7546389`: 32 documents, 191 chunks, 82 questions (68 answerable).
Chunking: {'strategy': 'section', 'chunk_size': 220, 'chunk_overlap': 40}.
Models: BAAI/bge-small-en-v1.5, cross-encoder/ms-marco-MiniLM-L6-v2 on cpu; Qdrant server; 2026-12-10T22:56:12+00:00.

### Retrieval quality (mean, 95% bootstrap interval)

| Strategy | Recall@5 | Recall@10 | Precision@5 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|
| dense | 0.904 [0.831, 0.971] | 0.985 [0.956, 1.000] | 0.203 [0.182, 0.224] | 0.787 [0.709, 0.864] | 0.834 [0.772, 0.894] |
| hybrid | 0.941 [0.882, 0.985] | 0.971 [0.926, 1.000] | 0.212 [0.191, 0.232] | 0.752 [0.673, 0.831] | 0.806 [0.744, 0.870] |
| hybrid+rerank | 0.926 [0.853, 0.985] | 0.985 [0.956, 1.000] | 0.206 [0.185, 0.226] | 0.894 [0.821, 0.955] | 0.916 [0.855, 0.965] |

### Paired difference to dense retrieval

| Strategy | Recall@5 | MRR@10 | nDCG@10 |
|---|---|---|---|
| hybrid | +0.037 [-0.022, +0.096] | -0.035 [-0.107, +0.036] | -0.028 [-0.087, +0.030] |
| hybrid+rerank | +0.022 [-0.066, +0.110] | +0.107 [+0.016, +0.199] | +0.082 [+0.008, +0.155] |

### MRR@10 by question category

| Strategy | distractor | lexical | multi | semantic |
|---|---|---|---|---|
| dense | 0.819 | 0.780 | 0.867 | 0.766 |
| hybrid | 0.722 | 0.865 | 0.917 | 0.681 |
| hybrid+rerank | 1.000 | 1.000 | 1.000 | 0.789 |

### Retrieval latency (ms)

| Strategy | p50 | p95 |
|---|---|---|
| dense | 29.3 | 35.7 |
| hybrid | 33.8 | 39.1 |
| hybrid+rerank | 313.8 | 429.1 |

### Evidence gate on the test split

| Strategy | Signal | Threshold | Answerable accepted | Unanswerable refused | Threshold tuned on dev | Balanced accuracy: configured / tuned |
|---|---|---|---|---|---|---|
| dense | dense | 0.500 | 100.0% | 0.0% | 0.650 | 0.500 / 0.446 |
| hybrid | dense | 0.500 | 100.0% | 0.0% | 0.650 | 0.500 / 0.446 |
| hybrid+rerank | dense | 0.500 | 100.0% | 0.0% | 0.650 | 0.500 / 0.446 |

