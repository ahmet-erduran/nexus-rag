Dataset `dd12f06bb7546389`: 32 documents, 191 chunks, 82 questions (68 answerable).
Chunking: {'strategy': 'section', 'chunk_size': 220, 'chunk_overlap': 40}.
Models: BAAI/bge-small-en-v1.5, cross-encoder/ms-marco-MiniLM-L6-v2 on cpu; Qdrant server; 2026-12-10T22:53:03+00:00.

### Retrieval quality (mean, 95% bootstrap interval)

| Strategy | Recall@5 | Recall@10 | Precision@5 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|
| dense | 0.904 [0.831, 0.971] | 0.985 [0.956, 1.000] | 0.203 [0.182, 0.224] | 0.787 [0.709, 0.864] | 0.834 [0.772, 0.894] |
| bm25 | 0.757 [0.647, 0.860] | 0.816 [0.721, 0.904] | 0.171 [0.144, 0.197] | 0.669 [0.566, 0.770] | 0.701 [0.607, 0.793] |
| hybrid | 0.868 [0.779, 0.941] | 0.956 [0.897, 1.000] | 0.197 [0.174, 0.221] | 0.731 [0.644, 0.817] | 0.785 [0.714, 0.855] |
| dense+rerank | 0.912 [0.838, 0.971] | 0.956 [0.897, 1.000] | 0.203 [0.182, 0.224] | 0.878 [0.800, 0.943] | 0.896 [0.825, 0.953] |
| bm25+rerank | 0.853 [0.765, 0.926] | 0.853 [0.765, 0.926] | 0.194 [0.168, 0.218] | 0.836 [0.745, 0.919] | 0.841 [0.750, 0.921] |
| hybrid+rerank | 0.926 [0.853, 0.985] | 0.956 [0.897, 1.000] | 0.206 [0.185, 0.226] | 0.889 [0.812, 0.953] | 0.905 [0.837, 0.961] |

### Paired difference to dense retrieval

| Strategy | Recall@5 | MRR@10 | nDCG@10 |
|---|---|---|---|
| bm25 | -0.147 [-0.265, -0.037] | -0.119 [-0.239, -0.005] | -0.133 [-0.237, -0.032] |
| hybrid | -0.037 [-0.118, +0.044] | -0.057 [-0.134, +0.023] | -0.049 [-0.114, +0.015] |
| dense+rerank | +0.007 [-0.074, +0.096] | +0.090 [-0.001, +0.177] | +0.062 [-0.012, +0.131] |
| bm25+rerank | -0.051 [-0.147, +0.037] | +0.048 [-0.058, +0.151] | +0.007 [-0.090, +0.100] |
| hybrid+rerank | +0.022 [-0.066, +0.110] | +0.101 [+0.007, +0.196] | +0.071 [-0.011, +0.150] |

### MRR@10 by question category

| Strategy | distractor | lexical | multi | semantic |
|---|---|---|---|---|
| dense | 0.819 | 0.780 | 0.867 | 0.766 |
| bm25 | 0.595 | 1.000 | 0.917 | 0.495 |
| hybrid | 0.722 | 0.865 | 0.917 | 0.638 |
| dense+rerank | 1.000 | 1.000 | 1.000 | 0.756 |
| bm25+rerank | 1.000 | 1.000 | 1.000 | 0.672 |
| hybrid+rerank | 1.000 | 1.000 | 1.000 | 0.777 |

### Retrieval latency (ms)

| Strategy | p50 | p95 |
|---|---|---|
| dense | 31.1 | 36.2 |
| bm25 | 6.3 | 7.5 |
| hybrid | 37.2 | 42.4 |
| dense+rerank | 378.0 | 488.1 |
| bm25+rerank | 385.7 | 624.5 |
| hybrid+rerank | 486.5 | 585.9 |

### Evidence gate on the test split

| Strategy | Signal | Threshold | Answerable accepted | Unanswerable refused | Threshold tuned on dev | Balanced accuracy: configured / tuned |
|---|---|---|---|---|---|---|
| dense | dense | 0.500 | 100.0% | 0.0% | 0.650 | 0.500 / 0.446 |
| bm25 | term_coverage | 0.100 | 100.0% | 0.0% | 0.732 | 0.500 / 0.513 |
| hybrid | dense | 0.500 | 100.0% | 0.0% | 0.650 | 0.500 / 0.446 |
| dense+rerank | dense | 0.500 | 100.0% | 0.0% | 0.650 | 0.500 / 0.446 |
| bm25+rerank | term_coverage | 0.100 | 100.0% | 0.0% | 0.732 | 0.500 / 0.513 |
| hybrid+rerank | dense | 0.500 | 100.0% | 0.0% | 0.650 | 0.500 / 0.446 |

### Answers: extractive / extractive

| Measure | Value |
|---|---|
| questions | 82 |
| errors | 0 |
| answerable_answered | 1.000 |
| unanswerable_refused | 0.071 |
| correct | 0.647 |
| answers_with_citation | 1.000 |
| answers_with_invalid_citation | 0.000 |
| lexical_support | 1.000 |
| question_answer_similarity | 0.718 |
| judge_faithful | n/a |
| judge_relevant | n/a |
| judged | 0 |
| input_tokens_mean | 0.000 |
| output_tokens_mean | 0.000 |
| generation_ms_p50 | 0.843 |
| generation_ms_p95 | 1.800 |
| first_token_ms_p50 | 0.734 |
| cost_usd_total | 0.000 |

