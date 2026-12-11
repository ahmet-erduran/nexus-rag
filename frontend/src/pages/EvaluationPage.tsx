import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../api/client";
import type { ChunkStrategy, Evaluation, EvaluationDetail, StrategyReport } from "../api/types";
import { IntervalChart } from "../components/charts";
import { ErrorNote, Field, PageHeader, Status } from "../components/ui";
import { formatDate, formatMs } from "../format";

const METRICS = {
  "recall@5": "Recall@5: evidence found in the first five passages",
  "mrr@10": "MRR@10: how early the first relevant passage appears",
  "ndcg@10": "nDCG@10: quality of the whole ranking",
  "precision@5": "Precision@5: share of the first five passages that is relevant",
};
const isActive = (run: Evaluation) => run.status === "pending" || run.status === "running";

export function EvaluationPage() {
  const queries = useQueryClient();
  const [selected, setSelected] = useState<string | null>(null);
  const [strategy, setStrategy] = useState<ChunkStrategy>("section");
  const [size, setSize] = useState(220);
  const runs = useQuery({
    queryKey: ["evaluations"],
    queryFn: () => api.get<Evaluation[]>("/evaluations"),
    refetchInterval: (query) => (query.state.data?.some(isActive) ? 3000 : false),
  });
  const start = useMutation({
    mutationFn: () =>
      api.post<Evaluation>("/evaluations", {
        chunking: {
          strategy,
          chunk_size: size,
          chunk_overlap: Math.min(40, Math.floor(size / 2)),
        },
      }),
    onSuccess: (run) => {
      setSelected(run.id);
      void queries.invalidateQueries({ queryKey: ["evaluations"] });
    },
  });
  const current = runs.data?.find((run) => run.id === selected) ?? runs.data?.[0];
  const detail = useQuery({
    queryKey: ["evaluation", current?.id, current?.status],
    queryFn: () => api.get<EvaluationDetail>(`/evaluations/${current?.id}`),
    enabled: current?.status === "completed",
  });
  return (
    <>
      <PageHeader
        title="Evaluation"
        intro="Compares six retrieval strategies on the bundled, labelled test questions. A run takes a few minutes on a CPU."
      />
      <form
        className="panel search-row"
        onSubmit={(event) => {
          event.preventDefault();
          start.mutate();
        }}
      >
        <Field label="Document splitting">
          <select
            value={strategy}
            onChange={(event) => setStrategy(event.target.value as ChunkStrategy)}
          >
            <option value="section">By section</option>
            <option value="recursive">By paragraph, then sentence</option>
            <option value="sentence">By sentence</option>
            <option value="fixed">Fixed size</option>
          </select>
        </Field>
        <Field label="Passage size in tokens">
          <input
            type="number"
            required
            min={32}
            max={420}
            value={size || ""}
            onChange={(event) => setSize(event.target.valueAsNumber)}
          />
        </Field>
        <button className="primary" disabled={start.isPending || !!runs.data?.some(isActive)}>
          Run evaluation
        </button>
      </form>
      <ErrorNote error={runs.error ?? start.error ?? detail.error} />
      {runs.data?.length === 0 && <p className="empty">No evaluation has been run yet.</p>}
      {!!runs.data?.length && (
        <div className="run-picker">
          <Field label="Run">
            <select value={current?.id} onChange={(event) => setSelected(event.target.value)}>
              {runs.data.map((run) => (
                <option key={run.id} value={run.id}>
                  {formatDate(run.created_at)}: {run.config.chunking?.strategy},{" "}
                  {run.config.chunking?.chunk_size} tokens
                </option>
              ))}
            </select>
          </Field>
          {current && <Status value={current.status} />}
        </div>
      )}
      <ErrorNote error={current?.error} />
      {detail.data?.results && <Results results={detail.data.results} />}
    </>
  );
}

function Results({ results }: { results: NonNullable<EvaluationDetail["results"]> }) {
  const { dataset, environment, strategies } = results;
  const reports = Object.entries(strategies);
  const metrics = Object.keys(METRICS);
  const categories = [...new Set(reports.flatMap(([, r]) => Object.keys(r.by_category)))].sort();
  return (
    <>
      <p className="muted">
        {dataset.answerable} answerable questions, {dataset.documents} documents, {dataset.chunks}{" "}
        passages. {environment.embedding_model} and {environment.reranker_model} on{" "}
        {environment.device}. Dataset {dataset.fingerprint}.
      </p>
      <p className="muted">
        Dots show the mean, bars the 95% bootstrap interval. Strategies whose bars overlap widely
        may not really differ.
      </p>
      <div className="chart-grid">
        {Object.entries(METRICS).map(([metric, title]) => (
          <IntervalChart
            key={metric}
            title={title}
            rows={reports.flatMap(([name, report]) => {
              const estimate = report.metrics[metric];
              return estimate ? [{ name, estimate }] : [];
            })}
          />
        ))}
      </div>
      <h2>All numbers</h2>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Strategy</th>
              {metrics.map((metric) => (
                <th key={metric} className="number">
                  {metric}
                </th>
              ))}
              <th className="number">nDCG@10 compared with dense</th>
              <th className="number">Median time</th>
              <th className="number">95th percentile</th>
            </tr>
          </thead>
          <tbody>
            {reports.map(([name, report]) => (
              <tr key={name}>
                <td>{name}</td>
                {metrics.map((metric) => (
                  <td key={metric} className="number">
                    {report.metrics[metric]?.mean.toFixed(3)}
                  </td>
                ))}
                <td className="number">{versus(report)}</td>
                <td className="number">{formatMs(report.latency_ms.p50)}</td>
                <td className="number">{formatMs(report.latency_ms.p95)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h2>MRR@10 by kind of question</h2>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Strategy</th>
              {categories.map((category) => (
                <th key={category} className="number">
                  {category}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {reports.map(([name, report]) => (
              <tr key={name}>
                <td>{name}</td>
                {categories.map((category) => (
                  <td key={category} className="number">
                    {report.by_category[category]?.["mrr@10"]?.toFixed(3)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function versus(report: StrategyReport): string {
  const value = report.versus_baseline?.["ndcg@10"];
  if (!value) return "baseline";
  const signed = (n: number) => (n >= 0 ? "+" : "−") + Math.abs(n).toFixed(3);
  return `${signed(value.difference)} (${signed(value.ci95[0])} to ${signed(value.ci95[1])})`;
}
