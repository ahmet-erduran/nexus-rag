#!/usr/bin/env bash
# Runs the historical English retrieval configurations with the current evaluator.
# Usage from backend/: bash ../eval/run_benchmarks.sh http://localhost:16333 ../.data/eval-en
set -euo pipefail
qdrant="${1:?Qdrant URL}"
out="${2:?output directory}"
mkdir -p "$out"
run() {
  local name="$1"
  shift
  uv run --no-sync nexus-eval --qdrant-url "$qdrant" --output "$out/$name.json" "$@" >"$out/$name.md"
  echo "$name done"
}
some=(--strategies dense hybrid hybrid+rerank)
run section-220 --provider extractive
run section-220-candidates-15 --set candidate_k=15 "${some[@]}"
run section-220-bm25-half --set bm25_weight=0.5 "${some[@]}"
for strategy in fixed sentence recursive; do
  run "$strategy-220" --chunk-strategy "$strategy" "${some[@]}"
done
run fixed-80 --chunk-strategy fixed --chunk-size 80 --chunk-overlap 15 "${some[@]}"
