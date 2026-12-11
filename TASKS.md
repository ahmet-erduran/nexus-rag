# Tasks and status

Criteria are defined in [PRD.md](PRD.md). "Verified" means that it was executed and observed, with the
evidence named. Last update: 2026-12-11.

## Phases

| Phase | Status |
|---|---|
| 1. Architecture and acceptance criteria | done |
| 2. Document ingestion | done |
| 3. Retrieval | done |
| 4. Generation and citations | done |
| 5. Evaluation framework and dataset | done |
| 6. Frontend | done |
| 7. Integration and deployment | done on one machine with Docker Compose |
| 8. Tests and benchmarks | done, see [BENCHMARKS.md](BENCHMARKS.md) |
| 9. Documentation and report | done |

## Last complete check

On 2026-12-11, with the final code on Windows 11:

- Backend: 209 tests passed, none skipped, with PostgreSQL, Qdrant, Redis, a Celery worker and the real
  embedding and reranking models. Ruff and strict mypy found nothing.
- Frontend: 14 tests passed. Lint, build and `npm audit` found nothing.
- `scripts/smoke_test.py` passed against the Docker Compose stack.
- An evaluation started in the browser gave the numbers of BENCHMARKS.md, except Recall@5 of hybrid
  search without reranking: 0.882 instead of 0.868, which is one question.
- Five safeguards were removed one at a time (membership, role, restricted documents in SQL and in
  Qdrant, document version). Tests failed every time.

## Acceptance criteria

| ID | Status | Evidence |
|---|---|---|
| ING-1 | verified | `test_all_formats_are_searchable_with_locations`, parser tests |
| ING-2 | verified | `test_pdf_keeps_page_numbers_and_title`, `test_csv_rows_carry_headers_and_row_numbers`, `test_page_and_row_ranges` |
| ING-3 | verified | Chunking tests; all four strategies benchmarked |
| ING-4 | verified | `test_identical_upload_is_deduplicated`, `test_concurrent_identical_uploads_create_one_document` |
| ING-5 | verified | `test_document_is_processed_by_a_celery_worker`, `test_queue_outage_is_reported_on_the_document`, smoke test |
| ING-6 | verified | `test_update_replaces_content_and_vectors`, `test_failed_update_keeps_the_old_version_searchable`, `test_passages_of_another_version_are_never_returned` |
| ING-7 | verified | `test_delete_removes_rows_vectors_and_file` |
| RET-1 | verified | `test_modes_expose_their_stages`; six strategies benchmarked |
| RET-2 | verified | `test_rrf_weights_and_stable_ties`, debugger, `nexus-eval --set` |
| RET-3 | verified | `test_debug_endpoint_exposes_every_stage`, checked in the browser |
| GEN-1 | partly verified | Ollama with a real model, also through the OpenAI-compatible adapter (one question). Anthropic only against a local protocol stub |
| GEN-2 | verified | `test_budget_is_never_exceeded_and_smaller_passages_still_fit`. The budget uses estimated tokens |
| GEN-3 | verified | `test_invalid_markers_are_removed` |
| GEN-4 | verified | `test_streams_answer_and_persists_conversation`, follow-up question in the browser |
| GEN-5 | verified, limited | `test_evidence_gate_rejects_only_off_topic_questions`, smoke test. How often a model refuses correctly depends on the model, see BENCHMARKS.md |
| GEN-6 | verified | `test_injected_document_is_flagged_and_contained`, delimiter tests. No measurement of how well a model resists |
| EVAL-1 | verified | `nexus-eval`, `eval/run_benchmarks.sh` |
| EVAL-2 | verified | `test_every_quote_is_in_its_document`, `test_generated_files_are_current` |
| EVAL-3 | verified | JSON files in `eval/results/` |
| SEC-1 | verified | `test_every_endpoint_denies_a_stranger` and the rest of `test_isolation.py`; tests fail when a check is removed; smoke test |
| SEC-2 | verified | `test_restricted_documents_are_hidden_from_members`, `test_index_filter_hides_restricted_points` |
| SEC-3 | verified | `test_key_is_encrypted_and_never_returned`, `test_credential_encryption_and_key_rotation` |
| SEC-4 | verified | `test_rejected_uploads`, `test_decompression_bomb_is_rejected`, `test_chunked_body_without_length_is_limited` |
| SEC-5 | verified | `test_rate_limits`, `test_redis_rate_limit_is_shared_and_atomic` |
| OPS-1 | verified | Built and started on Windows 11 with Docker Desktop, `scripts/smoke_test.py` passed |
| OPS-2 | verified | Offline suite in an environment without PyTorch |
| OPS-3 | verified | Migrations run on PostgreSQL 17, `alembic check` finds no difference |

## Not verified

- OpenAI and Anthropic cloud services, and the language model judge. No API keys were available.
- The GitHub Actions workflow has not run on GitHub. Its commands were run locally on Windows,
  except for starting the stack from an empty machine.
- GPU inference, ARM and macOS hosts, HTTPS behind a proxy.
- Load, many concurrent users, large collections.
- Accessibility with a screen reader.

## Technical debt and next steps

Ordered by expected benefit.

1. **Larger, realistic dataset.** 82 synthetic questions cannot separate close alternatives.
2. **Merge small sections** in the `section` chunker. Its median passage has 37 tokens, and the other
   strategies scored slightly better on this dataset.
3. **Answerability check** that does not rely on the language model, for example an entailment model.
4. Account functions: password reset, e-mail verification, two-factor authentication, deletion.
5. Audit log, and metrics in Prometheus format.
6. Record the usage of cancelled answers.
7. Other languages: multilingual models, and stemming by language.
8. OCR for scanned PDFs.
9. Connect to the address that was checked, to close the DNS gap described in SECURITY.md.
10. Automated browser tests. The interface has unit tests and was checked by hand.
