const metrics = [
  ["cache_hits", "Cache hits"],
  ["cache_misses", "Cache misses"],
  ["stale_responses", "Stale responses"],
  ["backend_calls", "Backend calls"],
  ["peak_backend_concurrency", "Peak backend concurrency"],
  ["p50_latency_ms", "p50"],
  ["p95_latency_ms", "p95"],
  ["stampedes", "Stampedes"],
];

export default function MetricStrip({ observation }) {
  return (
    <dl className="metrics">
      {metrics.map(([field, label]) => (
        <div key={field}>
          <dt id={field}>{label}</dt>
          <dd aria-labelledby={field}>
            {observation[field]}{field.endsWith("_ms") && " ms"}
          </dd>
        </div>
      ))}
    </dl>
  );
}
