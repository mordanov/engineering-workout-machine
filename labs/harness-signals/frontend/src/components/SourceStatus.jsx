const timeFormat = new Intl.DateTimeFormat("en-GB", {
  day: "numeric", month: "short", year: "numeric",
  hour: "2-digit", minute: "2-digit", timeZone: "UTC", timeZoneName: "short",
});

export function Timestamp({ value }) {
  if (!value || Number.isNaN(Date.parse(value))) return "Unknown";
  return <time dateTime={value}>{timeFormat.format(new Date(value))}</time>;
}

export default function SourceStatus({ sources, error: channelError }) {
  if (!sources.length && !channelError) return null;

  return (
    <section aria-labelledby="source-heading" className="sources" aria-live="polite">
      <h2 id="source-heading">Source status</h2>
      {!sources.length && <span className="badge unavailable">Unavailable</span>}
      <ul>
        {sources.map(({ source, state, fetched_at, error, warning_count }) => (
          <li key={source}>
            <strong>{source}</strong>
            <span className={`badge ${state}`}>{state}</span>
            {error && <span className="cause">{error}</span>}
            {state === "stale" && <span>Showing cached signals</span>}
            {fetched_at && <span>Last fetch: <Timestamp value={fetched_at} /></span>}
            {warning_count != null && (
              <span className={warning_count ? "cause" : ""}>
                {warning_count} {warning_count === 1 ? "warning" : "warnings"}
              </span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
