import { useEffect, useRef, useState } from "react";
import { loadChannel, refreshChannel } from "./api";
import SignalCard, { Comparison } from "./components/SignalCard";
import SourceStatus from "./components/SourceStatus";
import TopicFilters from "./components/TopicFilters";
import "./styles.css";

const comparisonLimit = 3;

function failedSources({ sources, signals }, error) {
  const bySource = new Map(sources.map((status) => [
    status.source, { ...status, state: "unavailable", error },
  ]));
  for (const { source, fetched_at } of signals) {
    bySource.set(source, { ...bySource.get(source), source, fetched_at, state: "stale", error });
  }
  return [...bySource.values()];
}

export default function App() {
  const lifetime = useRef(null);
  const [channel, setChannel] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [topic, setTopic] = useState("");
  const [days, setDays] = useState(0);
  const [selected, setSelected] = useState([]);

  useEffect(() => {
    const controller = new AbortController();
    lifetime.current = controller.signal;
    loadChannel(controller.signal).then((result) => {
      if (!controller.signal.aborted) setChannel(result);
    });
    return () => controller.abort();
  }, []);

  async function refresh() {
    const signal = lifetime.current;
    setRefreshing(true);
    try {
      const result = await refreshChannel(signal);
      if (signal.aborted) return;
      setChannel(result);
      setTopic((current) => result.signals.some((item) => item.topics.includes(current)) ? current : "");
      setSelected((ids) => ids.filter((id) => result.signals.some((item) => item.id === id)));
    } catch (error) {
      if (signal.aborted) return;
      const message = `Refresh request failed: ${error.message}`;
      setChannel((previous) => ({
        ...previous,
        error: message,
        sources: failedSources(previous, message),
      }));
    } finally {
      if (!signal.aborted) setRefreshing(false);
    }
  }

  function toggle(id) {
    setSelected((ids) => ids.includes(id) ? ids.filter((item) => item !== id) : [...ids, id]);
  }

  if (!channel) return <main><p role="status">Loading Harness Engineering Signals…</p></main>;

  const { signals, sources, error } = channel;
  const topics = [...new Set(signals.flatMap((item) => item.topics))].sort();
  const cutoff = Date.now() - days * 86400000;
  const namedSignals = signals.map((item) => ({
    ...item,
    label: signals.some((other) => other.id !== item.id && other.title === item.title)
      ? `${item.title} (${item.source}, ${item.url})`
      : item.title,
  }));
  const visible = namedSignals.filter((item) =>
    (!topic || item.topics.includes(topic)) && (!days || Date.parse(item.fetched_at) >= cutoff)
  );

  return (
    <main>
      <header>
        <a href="../">← All labs</a>
        <h1>Harness Engineering Signals</h1>
        <button disabled={refreshing} onClick={refresh}>
          {refreshing ? "Refreshing…" : "Refresh signals"}
        </button>
      </header>
      {error && <p role="alert">{error}{signals.length > 0 && ". Showing saved signals."}</p>}
      <SourceStatus sources={sources} error={error} />
      {signals.length === 0 ? (
        !error && <p role="status">No signals yet. Refresh to fetch the latest signals.</p>
      ) : (
        <>
          <div className="toolbar">
            <TopicFilters topics={topics} topic={topic} onTopic={setTopic} days={days} onDays={setDays} />
            <span role="status">Compare up to {comparisonLimit} · {selected.length} selected</span>
          </div>
          <Comparison signals={namedSignals.filter((item) => selected.includes(item.id))} onRemove={toggle} />
          <section aria-labelledby="signals-heading">
            <h2 id="signals-heading">Signals ({visible.length})</h2>
            {!visible.length && <p role="status">No signals match these filters.</p>}
            <div className="grid">
              {visible.map((item) => (
                <SignalCard
                  key={item.id}
                  signal={item}
                  state={sources.find((entry) => entry.source === item.source)?.state ?? "unknown"}
                  checked={selected.includes(item.id)}
                  disabled={selected.length >= comparisonLimit && !selected.includes(item.id)}
                  onToggle={() => toggle(item.id)}
                />
              ))}
            </div>
          </section>
        </>
      )}
    </main>
  );
}
