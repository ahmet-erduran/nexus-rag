Dataset `dd12f06bb7546389`: 32 documents, 129 chunks, 82 questions (68 answerable).
Chunking: {'strategy': 'fixed', 'chunk_size': 80, 'chunk_overlap': 15}.
Models: BAAI/bge-small-en-v1.5, cross-encoder/ms-marco-MiniLM-L6-v2 on cpu; Qdrant server; 2026-12-10T23:04:30+00:00.

### Retrieval quality (mean, 95% bootstrap interval)

| Strategy | Recall@5 | Recall@10 | Precision@5 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|
| dense | 0.882 [0.809, 0.956] | 0.926 [0.868, 0.985] | 0.209 [0.182, 0.235] | 0.704 [0.616, 0.789] | 0.755 [0.679, 0.825] |
| hybrid | 0.897 [0.824, 0.956] | 0.956 [0.897, 1.000] | 0.215 [0.188, 0.244] | 0.758 [0.674, 0.842] | 0.800 [0.727, 0.868] |
| hybrid+rerank | 0.926 [0.853, 0.985] | 0.971 [0.926, 1.000] | 0.226 [0.200, 0.259] | 0.862 [0.790, 0.926] | 0.883 [0.821, 0.936] |

### Paired difference to dense retrieval

| Strategy | Recall@5 | MRR@10 | nDCG@10 |
|---|---|---|---|
| hybrid | +0.015 [-0.059, +0.088] | +0.054 [-0.015, +0.126] | +0.045 [-0.013, +0.105] |
| hybrid+rerank | +0.044 [-0.029, +0.118] | +0.158 [+0.078, +0.246] | +0.128 [+0.063, +0.203] |

### MRR@10 by question category

| Strategy | distractor | lexical | multi | semantic |
|---|---|---|---|---|
| dense | 0.757 | 0.686 | 0.889 | 0.661 |
| hybrid | 0.806 | 0.883 | 0.917 | 0.655 |
| hybrid+rerank | 0.833 | 1.000 | 1.000 | 0.784 |

### Retrieval latency (ms)

| Strategy | p50 | p95 |
|---|---|---|
| dense | 23.9 | 30.2 |
| hybrid | 28.5 | 32.0 |
| hybrid+rerank | 388.9 | 440.2 |

### Evidence gate on the test split

| Strategy | Signal | Threshold | Answerable accepted | Unanswerable refused | Threshold tuned on dev | Balanced accuracy: configured / tuned |
|---|---|---|---|---|---|---|
| dense | dense | 0.500 | 100.0% | 0.0% | 0.680 | 0.500 / 0.408 |
| hybrid | dense | 0.500 | 100.0% | 0.0% | 0.680 | 0.500 / 0.408 |
| hybrid+rerank | dense | 0.500 | 100.0% | 0.0% | 0.680 | 0.500 / 0.408 |

