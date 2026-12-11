import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../api/client";
import type { RetrieveResult } from "../api/types";
import { RetrievalFields, tunable } from "../components/RetrievalFields";
import { InjectionNote } from "../components/SourcePreview";
import { ErrorNote } from "../components/ui";
import { formatMs } from "../format";
import { useKnowledgeBase } from "./KnowledgeBaseLayout";

const STAGES: Record<string, string> = {
  dense: "Dense search",
  bm25: "BM25 search",
  rrf: "Rank fusion",
  rerank: "Cross-encoder",
  load: "Load passages",
};

export function RetrievalPage() {
  const kb = useKnowledgeBase();
  const [query, setQuery] = useState("");
  const [options, setOptions] = useState(() => tunable(kb.retrieval));
  const search = useMutation({
    mutationFn: () =>
      api.post<RetrieveResult>(`/knowledge-bases/${kb.id}/retrieve`, {
        query,
        overrides: options,
      }),
  });
  return (
    <>
      <p className="muted intro">
        Run a search without generating an answer, and follow every passage through each stage.
        Changes here do not affect the saved settings.
      </p>
      <form
        className="panel"
        onSubmit={(event) => {
          event.preventDefault();
          search.mutate();
        }}
      >
        <div className="search-row">
          <input
            aria-label="Query"
            placeholder="Query"
            required
            maxLength={2000}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          <button className="primary" disabled={search.isPending}>
            {search.isPending ? "Searching…" : "Search"}
          </button>
        </div>
        <RetrievalFields value={options} onChange={setOptions} />
      </form>
      <ErrorNote error={search.error} />
      {search.data && <Result result={search.data} />}
    </>
  );
}

function Result({ result }: { result: RetrieveResult }) {
  const { evidence, context } = result;
  const ranked = result.stages.filter((stage) => stage.results.length > 0);
  const final = new Set(result.hits.map((hit) => hit.chunk_id));
  const ranks = ranked.map(
    (stage) => new Map(stage.results.map((item) => [item.chunk_id, item] as const)),
  );
  // Passages in the order of the last stage that saw them, best first.
  const order = [...new Set(ranked.toReversed().flatMap((s) => s.results.map((r) => r.chunk_id)))];
  return (
    <>
      <p className={evidence.sufficient ? "note good" : "note warning"}>
        {evidence.sufficient ? "On topic" : "Off topic: chat would refuse this question"}. Best{" "}
        {evidence.signal === "dense" ? "similarity" : "share of query terms"}:{" "}
        {evidence.score.toFixed(3)}, required: {evidence.threshold.toFixed(3)}.
      </p>
      <dl className="stats">
        {result.stages.map((stage) => (
          <div key={stage.name}>
            <dt>{STAGES[stage.name] ?? stage.name}</dt>
            <dd>{formatMs(stage.duration_ms)}</dd>
          </div>
        ))}
        <div>
          <dt>Total</dt>
          <dd>{formatMs(result.total_ms)}</dd>
        </div>
      </dl>
      <p className="muted">
        Keyword terms: {result.query_terms.join(", ") || "none"}
        {result.dropped > 0 && ` · ${result.dropped} outdated index entries ignored`}
      </p>

      <h2>Rank in each stage</h2>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Passage</th>
              {ranked.map((stage) => (
                <th key={stage.name} className="number">
                  {STAGES[stage.name] ?? stage.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {order.map((id) => (
              <tr key={id} className={final.has(id) ? "selected" : undefined}>
                <td>{result.candidates[id] ?? id}</td>
                {ranks.map((stage, index) => {
                  const item = stage.get(id);
                  return (
                    <td key={ranked[index]?.name} className="number">
                      {item ? (
                        <>
                          <strong>{item.rank}</strong>{" "}
                          <span className="muted">{item.score.toPrecision(3)}</span>
                        </>
                      ) : (
                        <span className="muted">not found</span>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted">
        Highlighted passages are passed on. Each cell shows the rank, then the score of that stage.
        Scores of different stages are not comparable.
      </p>

      <h2>Selected passages</h2>
      <ol className="passages">
        {result.hits.map((hit) => (
          <li key={hit.chunk_id}>
            <div>
              <strong>{hit.filename}</strong>{" "}
              <span className="muted">
                {[hit.location, hit.section].filter(Boolean).join(" · ")} ({hit.token_count} tokens)
              </span>
            </div>
            <InjectionNote flags={hit.injection_flags} />
            <p>{hit.text}</p>
          </li>
        ))}
      </ol>

      <details className="panel">
        <summary>
          Context sent to the model: {context.token_count} of {context.token_budget} tokens
          {context.skipped_duplicates > 0 && `, ${context.skipped_duplicates} duplicates left out`}
          {context.skipped_budget > 0 && `, ${context.skipped_budget} did not fit`}
        </summary>
        <pre>{context.text}</pre>
      </details>
    </>
  );
}
