import { useEffect, useRef, useState } from "react";
import { loadChannel, refreshChannel } from "./api";
import ArchitectureSignalCard from "./components/ArchitectureSignalCard";
import FreshnessBanner from "./components/FreshnessBanner";
import "./styles.css";

function failedRefresh({ signals, status }, error) {
  return {
    signals,
    status: {
      ...status,
      state: signals.length ? "stale" : "unavailable",
      fetched_at: status?.fetched_at ?? signals[0]?.fetched_at,
      error,
    },
  };
}

export default function App() {
  const lifetime = useRef(null);
  const [channel, setChannel] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [topic, setTopic] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    lifetime.current = controller.signal;
    loadChannel(controller.signal).then((result) => {
      if (!controller.signal.aborted) setChannel(result);
    });
    return () => controller.abort();
  }, []);

  async function refresh() {
    if (refreshing) return;
    const signal = lifetime.current;
    setRefreshing(true);
    try {
      const result = await refreshChannel(signal);
      if (signal.aborted) return;
      if (!result.signals.length && channel.signals.length && result.status?.state !== "fresh") {
        setChannel(failedRefresh(channel, result.status?.error ?? "Refresh failed"));
        return;
      }
      setChannel(result);
      setTopic((current) => result.signals.some((item) => item.topics.includes(current)) ? current : "");
    } catch (error) {
      if (!signal.aborted) setChannel(failedRefresh(channel, `Refresh failed: ${error.message}`));
    } finally {
      if (!signal.aborted) setRefreshing(false);
    }
  }

  if (!channel) return <main><p role="status">Loading architecture signals…</p></main>;

  const { signals, status, error } = channel;
  const topics = [...new Set(signals.flatMap((item) => item.topics))].sort();
  const visible = signals.filter((item) => !topic || item.topics.includes(topic));

  return (
    <main>
      <header>
        <a href="../">← All labs</a>
        <h1>AI &amp; Software Architecture Signals</h1>
        <p>Explore a resource, classify its title, then compare your choice with a reference.</p>
      </header>
      <FreshnessBanner status={status} refreshing={refreshing} onRefresh={refresh} />
      {error && <p role="alert">{error}</p>}
      {!signals.length ? (
        !error && <p role="status">No signals yet. Refresh to load the latest issue previews.</p>
      ) : (
        <>
          <div className="toolbar">
            <h2>Signals ({visible.length})</h2>
            <label>
              Filter by topic
              <select value={topic} onChange={(event) => setTopic(event.target.value)}>
                <option value="">All topics</option>
                {topics.map((name) => <option key={name}>{name}</option>)}
              </select>
            </label>
          </div>
          <div className="cards">
            {visible.map((item) => (
              <ArchitectureSignalCard
                key={`${item.id}:${item.title}`}
                signal={item}
                status={status}
              />
            ))}
          </div>
        </>
      )}
    </main>
  );
}
