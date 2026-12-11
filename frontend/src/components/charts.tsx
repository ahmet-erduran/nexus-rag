import type { MetricEstimate } from "../api/types";

/** Mean and 95% interval per strategy on a shared 0 to 1 axis. One series, so one colour. */
export function IntervalChart({
  title,
  rows,
}: {
  title: string;
  rows: { name: string; estimate: MetricEstimate }[];
}) {
  const percent = (value: number) => `${value * 100}%`;
  return (
    <figure className="interval-chart">
      <figcaption>{title}</figcaption>
      {rows.map(({ name, estimate }) => {
        const [low, high] = estimate.ci95;
        const detail = `${name}: ${estimate.mean.toFixed(3)}, 95% interval ${low.toFixed(3)} to ${high.toFixed(3)}`;
        return (
          <div key={name} className="interval-row" title={detail}>
            <span>{name}</span>
            <div className="track" role="img" aria-label={detail}>
              <i className="range" style={{ left: percent(low), width: percent(high - low) }} />
              <i className="dot" style={{ left: percent(estimate.mean) }} />
            </div>
            <span className="number">{estimate.mean.toFixed(3)}</span>
          </div>
        );
      })}
      <div className="interval-row axis" aria-hidden="true">
        <span />
        <div>
          <span>0</span>
          <span>0.5</span>
          <span>1</span>
        </div>
        <span />
      </div>
    </figure>
  );
}

export function DailyBars({
  title,
  days,
}: {
  title: string;
  days: { day: string; value: number }[];
}) {
  const max = Math.max(1, ...days.map((day) => day.value));
  return (
    <figure className="daily-bars">
      <figcaption>
        {title} <span className="muted">(highest: {max})</span>
      </figcaption>
      <div className="bars">
        {days.map(({ day, value }) => (
          <div
            key={day}
            className="bar-slot"
            title={`${day}: ${value}`}
            role="img"
            aria-label={`${day}: ${value}`}
          >
            <i style={{ height: `${(value / max) * 100}%` }} />
          </div>
        ))}
      </div>
      <div className="bar-axis muted" aria-hidden="true">
        <span>{days[0]?.day}</span>
        <span>{days.at(-1)?.day}</span>
      </div>
    </figure>
  );
}
