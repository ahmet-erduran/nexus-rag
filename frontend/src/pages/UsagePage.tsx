import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../api/client";
import type { Usage } from "../api/types";
import { DailyBars } from "../components/charts";
import { ErrorNote, PageHeader } from "../components/ui";
import { fillDays, formatCost, formatMs, formatNumber } from "../format";

export function UsagePage() {
  const [days, setDays] = useState(30);
  const usage = useQuery({
    queryKey: ["usage", days],
    queryFn: () => api.get<Usage>(`/usage?days=${days}`),
    placeholderData: (previous) => previous,
  });
  const data = usage.data;
  return (
    <>
      <PageHeader
        title="Usage"
        intro="Your own questions, in all knowledge bases."
        actions={
          <select
            aria-label="Period"
            value={days}
            onChange={(event) => setDays(Number(event.target.value))}
          >
            <option value={7}>Last 7 days</option>
            <option value={30}>Last 30 days</option>
            <option value={90}>Last 90 days</option>
          </select>
        }
      />
      <ErrorNote error={usage.error} />
      {data && data.totals.questions === 0 && (
        <p className="empty">No questions were asked in this period.</p>
      )}
      {data && data.totals.questions > 0 && (
        <>
          <dl className="stats">
            <Stat label="Questions" value={formatNumber(data.totals.questions)} />
            <Stat label="Refused" value={formatNumber(data.totals.refused)} />
            <Stat label="Input tokens" value={formatNumber(data.totals.input_tokens)} />
            <Stat label="Output tokens" value={formatNumber(data.totals.output_tokens)} />
            <Stat
              label={
                data.totals.unpriced_questions > 0
                  ? `Estimated cost, without ${data.totals.unpriced_questions} questions of unknown price`
                  : "Estimated cost"
              }
              value={formatCost(data.totals.cost_usd)}
            />
          </dl>
          <DailyBars
            title="Questions per day"
            days={fillDays(data.days, data.by_day, new Date())}
          />
          <h2>By model</h2>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Model</th>
                  <th className="number">Questions</th>
                  <th className="number">Input tokens</th>
                  <th className="number">Output tokens</th>
                  <th className="number">Average retrieval</th>
                  <th className="number">Average generation</th>
                  <th className="number">Cost</th>
                </tr>
              </thead>
              <tbody>
                {data.by_model.map((row) => (
                  <tr key={`${row.provider}/${row.model}`}>
                    <td>
                      {row.model} <span className="muted">{row.provider}</span>
                    </td>
                    <td className="number">{formatNumber(row.questions)}</td>
                    <td className="number">{formatNumber(row.input_tokens)}</td>
                    <td className="number">{formatNumber(row.output_tokens)}</td>
                    <td className="number">{formatMs(row.avg_retrieval_ms)}</td>
                    <td className="number">{formatMs(row.avg_generation_ms)}</td>
                    <td className="number">
                      {formatCost(row.unpriced_questions === row.questions ? null : row.cost_usd)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}
