const timestamp = new Intl.DateTimeFormat("en", {
  dateStyle: "medium", timeStyle: "short", timeZone: "UTC",
});

export function SignalTime({ value }) {
  return <time dateTime={value}>{timestamp.format(new Date(value))} UTC</time>;
}

export default function FreshnessBanner({ status, refreshing, onRefresh }) {
  const state = status?.state ?? "unknown";
  const warnings = status?.warning_count ?? 0;
  return (
    <section className="banner" aria-label="Source freshness" data-state={state}>
      <div role="status">
        <strong>Dear Architects · {state}</strong>
        {status?.fetched_at && <span>Last fetched <SignalTime value={status.fetched_at} /></span>}
        {state === "stale" && <span>Showing saved signals.</span>}
        {status?.error && <span>{status.error}</span>}
        {warnings > 0 && <span>{warnings} {warnings === 1 ? "warning" : "warnings"}</span>}
      </div>
      <button type="button" disabled={refreshing} onClick={onRefresh}>
        {refreshing ? "Refreshing…" : "Refresh signals"}
      </button>
    </section>
  );
}
