# Benchmarks

## Independent audit, 11 December 2026

The retrieval timings below describe the synthetic evaluator, which uses Qdrant IDF with a fully
visible collection. User-facing BM25 now calculates IDF from the caller's visible passages. Its
query-time scan has a separate performance profile.

### English retrieval

The audit reran all six strategies against Qdrant 1.20.3 with the existing CPU model weights. The dataset fingerprint was `dd12f06bb7546389` and the index held 191 passages from 32 documents. The same 68 answerable questions contributed to ranking metrics. The run used four PyTorch threads while other audit work shared the machine, so elapsed times describe this run. [Full report](eval/results/audit-en-server.md) · [Per-question results](eval/results/audit-en-server.json)

| Strategy | Prior Recall@5 | Audit Recall@5 | Audit MRR@10 | Audit nDCG@10 |
|---|---:|---:|---:|---:|
| BM25 | 0.757 | 0.757 | 0.669 | 0.701 |
| Dense | 0.904 | 0.904 | 0.787 | 0.834 |
| Hybrid | 0.868 | 0.882 | 0.734 | 0.788 |
| BM25 + reranking | 0.853 | 0.853 | 0.836 | 0.841 |
| Dense + reranking | 0.912 | 0.912 | 0.878 | 0.896 |
| Hybrid + reranking | 0.926 | 0.926 | 0.889 | 0.905 |

The first audit attempt shared Qdrant with the integration suite. Its teardown removes collections with the legacy `kb_` prefix, which the old evaluator also used. The table uses the subsequent successful `eval_` run. The evaluator now confirms the exact indexed point count before it scores queries. The small Hybrid difference falls within the per-question sampling interval. The available reports do not establish its exact cause.

### Turkish retrieval

The original Turkish fixture contains four documents, eight passages and eleven questions, eight of them answerable. The run uses embedded Qdrant, English BGE and MiniLM weights, and the pipeline's English lexical analyzer. Ranked five results already cover most of this corpus. Inspect Recall@1, the similar-document cases and the two multi-document questions before drawing conclusions. [Fixture](eval/dataset-tr) · [Full report](eval/results/audit-tr.md) · [Per-question results](eval/results/audit-tr.json)

| Strategy | Recall@1 | Recall@5 | MRR@10 | nDCG@10 |
|---|---:|---:|---:|---:|
| BM25 | 0.875 | 1.000 | 1.000 | 1.000 |
| Dense | 0.625 | 1.000 | 0.838 | 0.867 |
| Hybrid | 0.875 | 1.000 | 1.000 | 1.000 |
| BM25 + reranking | 0.875 | 1.000 | 1.000 | 0.985 |
| Dense + reranking | 0.875 | 1.000 | 1.000 | 0.975 |
| Hybrid + reranking | 0.875 | 1.000 | 1.000 | 0.975 |

The configured retrieval threshold rejected zero of two Turkish test negatives in dense and hybrid mode, and one of two in BM25 mode. This fixture checks Turkish character handling and the retrieval pipeline. Broader Turkish validity requires a larger held-out corpus and a multilingual model comparison.

### English generation

Both fresh runs used embedded Qdrant, the audited English dataset, and the same application defaults for hybrid retrieval with reranking, six results and a 2,500 approximate-token source budget. Ollama 0.40.21 ran the cached `qwen2.5:1.5b` Q4_K_M model at temperature 0 with an 8,192-token context and a 1,024-token output cap. The runs had zero provider errors. [Extractive report](eval/results/audit-en-embedded.md) · [Qwen report](eval/results/audit-en-qwen.md) · [Qwen answers](eval/results/audit-en-qwen.json)

| Measure | Extractive | Qwen 1.5B |
|---|---:|---:|
| Expected phrases matched | 44/68 | 50/68 |
| Correct core answer on manual review | — | 52/68 |
| Unanswerable questions refused by runtime | 1/14 | 9/14 |
| Unanswerable questions refused on manual review | — | 10/14 |
| Displayed answers with a valid citation | 81/81 | 23/65 |
| Unique per-answer citations pointing to a labelled evidence passage on answerable questions | 40.0% | 20/48 (41.7%) |
| Cited answers with a correct core answer supported by the cited passage(s), manual replay | — | 18/23 |
| First token p50 | 0.8 ms | 363 ms |
| Generation p50 / p95 | 0.9 / 2.3 ms | 598 / 1,371 ms |

The extractive mode can include the expected phrase alongside irrelevant text. The Qwen review credited a correct direct yes/no and equivalent numeric wording, and rejected a contradictory verdict even when both expected numbers appeared. Adjustments to the automatic answer score were `h07`, `h17` and `h46` accepted, and `t20` rejected. On unanswered questions, `h52` gave a clear free-text refusal. The four unsupported answers were `h50`, `h51`, `h54` and `t25`. The reviewer scored the core requested answer, so unrelated extra detail needs a separate faithfulness review. Label-based citation precision estimates whether the cited passage contains benchmark evidence. A passage can support an incidental claim without containing the gold quote, and a valid citation can accompany a wrong claim.

The manual citation check replayed the saved retrieval settings over the same data and inspected the passages corresponding to the recorded citation numbers. Five cited outputs failed the core-answer criterion. `h04` confused the regular deadline with an exception, `h12` claimed the answer was absent, `h15` misread the light's meaning for data loss, `h51` cited setup passages for a feature absent from the documents, and `t19` gave the right cleaning action while citing two general maintenance passages that do not support it. Passing this criterion requires at least one cited source, or a combination, that supports the core answer. Superfluous citations and unsupported ancillary claims can still be present.

Of the 18 Qwen automatic failures on answerable questions, four missed some labelled evidence during retrieval. Fourteen had complete labelled evidence in the model context, including cases that quoted a neighbouring deadline, copied every source number, or emitted only citation markers. Prior results counted an automatic 49/68, 8/14 refusals and 24/64 cited answers. Those counts match the saved rows. Hardware, backend, and scorer differ here, so the numerical changes do not establish a prompt or model improvement. The old report's six missed refusals include two explanations that said the information was unavailable in free text.

The RTX 4070 Laptop GPU reported 8,188 MiB total and 6,655 MiB free before tests. Windows reported approximately 13.7 GiB physical RAM with 0.37 GiB available at one preflight sample and 118.3 GiB free disk space. Ollama reported all 1,367,059,988 loaded bytes in VRAM for Qwen, and its container used 2.009 GiB of RAM at one sample. These are point samples. The only installed model was Qwen 1.5B, digest `65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b`. The stronger-model comparison remains a reproducible procedure because no second model was installed.

### Reproducing the audit

~~~powershell
# Repository root
docker compose -f docker-compose.test.yml up -d --wait
New-Item -ItemType Directory -Force .data/eval | Out-Null
cd backend
uv sync --frozen --extra ml
$env:NEXUS_MODEL_THREADS = "4"
uv run --no-sync nexus-eval --dataset ../eval/dataset --qdrant-url http://127.0.0.1:16333 --output ../.data/eval/english.json
uv run --no-sync nexus-eval --dataset ../eval/dataset-tr --output ../.data/eval/turkish.json
~~~

On Bash, set the thread count with `export NEXUS_MODEL_THREADS=4`. The CLI and the web evaluator use transient in-memory collections by default. If a force-killed CLI run had an explicit Qdrant URL, its stderr contains the `eval_<id>` collection name. Confirm that run is stopped, then pass its ID without the `eval_` prefix to `nexus-eval --qdrant-url <url> --cleanup-evaluation <id>`. This command targets the evaluation namespace. Older collections with a `kb_` prefix need operator identification before any cleanup.

To compare two installed local models, start Ollama on loopback, capture `ollama list`, and record its version and model digests. Use the same host, dataset, retrieval settings and output limits. Run serially with one warm-up for each model. Record loaded VRAM with `ollama ps`, total GPU memory with `nvidia-smi`, and process or container RAM over the run. Keep cold load time separate from warm generation latency.

~~~powershell
$baseline = "qwen2.5:1.5b"
$candidate = "<exact installed model tag>"
uv run --no-sync nexus-eval --dataset ../eval/dataset --strategies hybrid+rerank --provider ollama --base-url http://localhost:11434 --model $baseline --output ../.data/eval/baseline.json
uv run --no-sync nexus-eval --dataset ../eval/dataset --strategies hybrid+rerank --provider ollama --base-url http://localhost:11434 --model $candidate --output ../.data/eval/candidate.json
~~~

Score all 82 questions, including failures. Review paraphrases, contradictory answers containing the expected phrase, each cited claim, and free-text refusals. The automatic expected-match, citation-to-label and refusal figures are distinct from those human judgments. Compare stage failures using `retrieval_evidence_recall` and `context_evidence_recall` for each question.

## Historical developer runs

The following numbers come from the previous developer's result files in [`eval/results/`](eval/results).

## Summary

1. Reranking gives the largest improvement in ranking, and costs most of the retrieval time.
2. Hybrid search with reranking has the best averages. Compared with plain dense search, only its gain
   in MRR is larger than the statistical uncertainty.
3. Hybrid search *without* reranking does not beat dense search with the default chunking.
4. The retrieval score cannot tell whether a fitting document really contains the answer.
5. A 1.5B language model is too small for dependable answers: 49 of 68 were correct, and it answered
   6 of 14 questions that it should have refused.

## Setup

| | |
|---|---|
| Dataset | 32 synthetic documents about a fictional company, 82 questions: 68 answerable, 14 not. Fingerprint `dd12f06bb7546389` |
| Labels | Verbatim quotes. A passage is relevant if it contains the quote |
| Models | `BAAI/bge-small-en-v1.5`, `cross-encoder/ms-marco-MiniLM-L6-v2` |
| Hardware | Laptop, Intel CPU with 28 threads (8 used per model), Windows 11, no GPU |
| Services | Qdrant 1.20.3 in Docker |
| Retrieval | 30 candidates per method, RRF with k = 60, 10 results |
| Intervals | 95% bootstrap over questions |

The questions fall into four answerable categories: `semantic` (paraphrases), `lexical` (codes and
names), `distractor` (the right one among many nearly identical documents) and `multi` (evidence in
several places).

## Retrieval strategies

Section chunking, 191 passages ([section-220](eval/results/section-220.md)):

| Strategy | Recall@5 | MRR@10 | nDCG@10 | p50 | p95 |
|---|---|---|---|---|---|
| bm25 | 0.757 [0.647, 0.860] | 0.669 [0.566, 0.770] | 0.701 [0.607, 0.793] | 6 ms | 8 ms |
| dense | 0.904 [0.831, 0.971] | 0.787 [0.709, 0.864] | 0.834 [0.772, 0.894] | 31 ms | 36 ms |
| hybrid | 0.868 [0.779, 0.941] | 0.731 [0.644, 0.817] | 0.785 [0.714, 0.855] | 37 ms | 42 ms |
| bm25 + rerank | 0.853 [0.765, 0.926] | 0.836 [0.745, 0.919] | 0.841 [0.750, 0.921] | 386 ms | 625 ms |
| dense + rerank | 0.912 [0.838, 0.971] | 0.878 [0.800, 0.943] | 0.896 [0.825, 0.953] | 378 ms | 488 ms |
| **hybrid + rerank** | **0.926** [0.853, 0.985] | **0.889** [0.812, 0.953] | **0.905** [0.837, 0.961] | 487 ms | 586 ms |

Difference to dense search on the same questions. An interval without zero is in bold:

| Strategy | Recall@5 | MRR@10 | nDCG@10 |
|---|---|---|---|
| bm25 | **-0.147 [-0.265, -0.037]** | **-0.119 [-0.239, -0.005]** | **-0.133 [-0.237, -0.032]** |
| hybrid | -0.037 [-0.118, +0.044] | -0.057 [-0.134, +0.023] | -0.049 [-0.114, +0.015] |
| bm25 + rerank | -0.051 [-0.147, +0.037] | +0.048 [-0.058, +0.151] | +0.007 [-0.090, +0.100] |
| dense + rerank | +0.007 [-0.074, +0.096] | +0.090 [-0.001, +0.177] | +0.062 [-0.012, +0.131] |
| hybrid + rerank | +0.022 [-0.066, +0.110] | **+0.101 [+0.007, +0.196]** | +0.071 [-0.011, +0.150] |

These are fifteen comparisons without a correction for multiple testing, so read the single
improvement as likely rather than proven.

MRR@10 by category:

| Strategy | semantic | lexical | distractor | multi |
|---|---|---|---|---|
| bm25 | 0.495 | 1.000 | 0.595 | 0.917 |
| dense | 0.766 | 0.780 | 0.819 | 0.867 |
| hybrid | 0.638 | 0.865 | 0.722 | 0.917 |
| hybrid + rerank | 0.777 | 1.000 | 1.000 | 1.000 |

Dense and BM25 fail on different questions, which is the reason to combine them. Rank fusion alone
gives both the same influence, so poor BM25 results harm paraphrased questions.

## Chunking

Hybrid search with reranking:

| Chunking | Passages | Recall@5 | MRR@10 | nDCG@10 | p50 |
|---|---|---|---|---|---|
| [sentence, 220](eval/results/sentence-220.md) | 50 | 0.971 [0.926, 1.000] | 0.918 [0.854, 0.971] | 0.924 [0.868, 0.970] | 677 ms |
| [recursive, 220](eval/results/recursive-220.md) | 50 | 0.926 [0.853, 0.985] | 0.907 [0.838, 0.966] | 0.910 [0.845, 0.969] | 805 ms |
| [section, 220](eval/results/section-220.md) (default) | 191 | 0.926 [0.853, 0.985] | 0.889 [0.812, 0.953] | 0.905 [0.837, 0.961] | 487 ms |
| [fixed, 220](eval/results/fixed-220.md) | 50 | 0.941 [0.882, 0.985] | 0.895 [0.820, 0.958] | 0.903 [0.832, 0.960] | 983 ms |
| [fixed, 80](eval/results/fixed-80.md) | 129 | 0.926 [0.853, 0.985] | 0.862 [0.790, 0.926] | 0.883 [0.821, 0.936] | 389 ms |

All intervals overlap. The comparison also favours large passages: the first five contain several
times more text than five sections, whose median length is 37 tokens. `section` remains the default
for its precise citations, not for its score.

## Other parameters

Hybrid search with reranking, section chunking:

| Change | Recall@5 | nDCG@10 | p50 |
|---|---|---|---|
| none | 0.926 | 0.905 | 487 ms |
| [15 candidates](eval/results/section-220-candidates-15.md) instead of 30 | 0.926 | 0.916 | 314 ms |
| [BM25 weight 0.5](eval/results/section-220-bm25-half.md) instead of 1 | 0.912 | 0.896 | 652 ms |

Neither change makes a difference beyond the uncertainty. The default stays at 30 candidates, because
15 of 191 passages are 8% of this corpus, which says little about a large one. Latencies of separate
runs differ by up to a third for the same work (compare the first and last row), so compare them only
within one run.

## Refusing without evidence

The first version refused when the reranker's best score was below 0.05. The
[first run](eval/results/section-220-before-tuning.md) showed the problem on the test split:

| Gate | Answerable accepted | Unanswerable refused |
|---|---|---|
| reranker score ≥ 0.05 (before) | 75.0% | 14.3% |
| similarity ≥ 0.5 (now) | 100% | 0% |

Neither separates the two groups. All unanswerable questions in the dataset ask for a detail that is
missing from a fitting document, so similarity is high by design. A threshold tuned on the
development split was no better than chance on the test split (balanced accuracy 0.446 and 0.542). The
gate therefore has the modest task of stopping clearly off-topic questions, such as a request for a
recipe, and the language model has to refuse the rest. The 0.5 was set just below the lowest
answerable question of the development split (0.567).

The same run documents the old reranker settings: batches of 32 and 20 threads had a median of
1,284 ms for hybrid search with reranking, against 487 ms now, with the same ranking quality.

## Answers

Hybrid search with reranking, all 82 questions. `Correct` means that the answer contains the expected
words. The model is `qwen2.5:1.5b` in Ollama on the CPU.

| Answers from | Correct | Answerable, but refused | Unanswerable and refused | Answers with a citation |
|---|---|---|---|---|
| [Extractive mode](eval/results/section-220.md), no model | 44 of 68 | 0 of 68 | 1 of 14 | 81 of 81 |
| [**qwen2.5:1.5b**](eval/results/answers-ollama-qwen2.5-1.5b.md) | **49 of 68** | 10 of 68 | 8 of 14 | 24 of 64 |

The median time to the first word was 4.5 seconds, and 5.7 seconds to the complete answer.

This model is too small for real use. It got 72% of the answerable questions right, answered 6 of 14
questions that it should have refused, and rarely cited its sources. The interface therefore marks
answers without a citation. Two of the 6 did say that the sources lack the answer, but in their own
words, which the metric does not recognise as a refusal.

### Reminding the model of the rules

The low citation rate suggested repeating the rules after the question. Four versions were tried:

| Text after the question | Correct | Development / test | Answerable, but refused | Unanswerable and refused | With a citation |
|---|---|---|---|---|---|
| [None, first run](eval/results/answers-ollama-qwen2.5-1.5b-before-reminder.md) | 48 of 68 | 26 / 22 | 2 of 68 | 7 of 14 | 28 of 73 |
| [Short reminder](eval/results/answers-ollama-qwen2.5-1.5b-short-reminder.md) | 19 of 68 | 9 / 10 | 8 of 68 | 12 of 14 | 59 of 62 |
| [With an example sentence](eval/results/answers-ollama-qwen2.5-1.5b-example-reminder.md) | 48 of 68 | 25 / 23 | 1 of 68 | 4 of 14 | 72 of 77 |
| [With the refusal rule](eval/results/answers-ollama-qwen2.5-1.5b-refusal-reminder.md) | 32 of 68 | 16 / 16 | 32 of 68 | 13 of 14 | 28 of 37 |
| [Citation rule only](eval/results/answers-ollama-qwen2.5-1.5b-citation-reminder.md) | 35 of 68 | 18 / 17 | 29 of 68 | 13 of 14 | 38 of 40 |
| [**None, final code**](eval/results/answers-ollama-qwen2.5-1.5b.md) | 49 of 68 | 25 / 24 | 10 of 68 | 8 of 14 | 24 of 64 |

None of them was kept, because none gave more correct answers on the 36 development questions:

- **Bare citations.** Reminded to cite, the model often answered with nothing but `[1]`. Since the
  short reminder, the code treats this as a refusal. That explains most refusals in the last two
  versions, and makes their refusal of unanswerable questions look better than it is.
- **Copied example.** The example sentence appeared word for word in 12 answers. The averages of that
  version look best, and only reading the answers showed the problem.

The two runs without a reminder differ in how the code recognises refusals: the final code also
accepts the refusal marker in the middle of an answer. One question more or less is noise.

## Limits of this evaluation

- **Small:** one question is 1.5 percentage points. Differences of a few points mean nothing.
- **Synthetic:** the documents are short, clean and English, and were written by the same author as the
  questions. Expect lower numbers on real documents.
- **Reused:** retrieval defaults were chosen while looking at the whole dataset. Only the gate and the
  prompt comparison separate development and test questions.
- **`Correct` is strict and shallow:** it rejects a right answer in other words, and accepts a wrong
  one that contains the expected words.
- **Lexical support** counts how many words of an answer occur in the passages. It notices invented
  words but not wrong combinations, so it is only a weak sign of faithfulness.
- **Not measured:** faithfulness with a judge model, answers of large models, concurrent users,
  large collections, resistance to prompt injection.

## Reproduce

```bash
docker compose -f docker-compose.test.yml up -d --wait
cd backend
uv sync --extra ml
bash ../eval/run_benchmarks.sh http://127.0.0.1:16333 ../.data/eval-en
```

The current script requires a second argument for the output directory. Use a dedicated directory to preserve historical outputs. Numerical ties and backend differences can change rankings. For answers, with Ollama running:

```bash
uv run nexus-eval --strategies hybrid+rerank --provider ollama --model qwen2.5:1.5b \
  --base-url http://127.0.0.1:11434
```
