import type { RetrievalConfig, RetrievalMode } from "../api/types";
import { Field } from "./ui";

export type Tunable = Pick<
  RetrievalConfig,
  "mode" | "rerank" | "top_k" | "candidate_k" | "rrf_k" | "dense_weight" | "bm25_weight"
>;

export function tunable(config: RetrievalConfig): Tunable {
  const { mode, rerank, top_k, candidate_k, rrf_k, dense_weight, bm25_weight } = config;
  return { mode, rerank, top_k, candidate_k, rrf_k, dense_weight, bm25_weight };
}

export function RetrievalFields<T extends Tunable>({
  value,
  onChange,
}: {
  value: T;
  onChange: (value: T) => void;
}) {
  const numeric = (key: keyof Tunable, min: number, max: number, step = 1) => ({
    type: "number",
    required: true,
    min,
    max,
    step,
    value: Number.isNaN(value[key]) ? "" : String(value[key]),
    onChange: (event: React.ChangeEvent<HTMLInputElement>) =>
      onChange({ ...value, [key]: event.target.valueAsNumber }),
  });
  return (
    <div className="field-grid">
      <Field label="Search method">
        <select
          value={value.mode}
          onChange={(event) => onChange({ ...value, mode: event.target.value as RetrievalMode })}
        >
          <option value="hybrid">Hybrid (dense and BM25)</option>
          <option value="dense">Dense: by meaning</option>
          <option value="bm25">BM25: by keyword</option>
        </select>
      </Field>
      <Field label="Passages used">
        <input {...numeric("top_k", 1, 50)} />
      </Field>
      <Field label="Candidates searched">
        <input {...numeric("candidate_k", 1, 200)} />
      </Field>
      {value.mode === "hybrid" && (
        <>
          <Field label="RRF constant k">
            <input {...numeric("rrf_k", 1, 1000)} />
          </Field>
          <Field label="Dense weight">
            <input {...numeric("dense_weight", 0, 10, 0.1)} />
          </Field>
          <Field label="BM25 weight">
            <input {...numeric("bm25_weight", 0, 10, 0.1)} />
          </Field>
        </>
      )}
      <label className="check">
        <input
          type="checkbox"
          checked={value.rerank}
          onChange={(event) => onChange({ ...value, rerank: event.target.checked })}
        />
        Rerank with cross-encoder
      </label>
    </div>
  );
}
