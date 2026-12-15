import { Timestamp } from "./SourceStatus";

const reasons = {
  constraints: "A bounded environment limits what an agent can change when it takes a wrong turn.",
  context: "Keeping the right context in view helps an agent carry decisions across steps.",
  verification: "A passing test gives the agent a concrete stopping condition instead of a guess.",
  "control loops": "Feeding results back into the next step lets an agent correct course.",
  observability: "A trace shows which tool call or decision first took the agent off course.",
  tooling: "Clear tool inputs and outputs make each agent action easier to check.",
};

function whyItMatters(topics) {
  return reasons[topics[0]] ?? "A harness shapes how an agent acts, checks its work and decides when to stop.";
}

export default function SignalCard({ signal, state, checked, disabled, onToggle }) {
  const { label, title, source, url, published_at, fetched_at, topics, excerpt, confidence } = signal;
  return (
    <article aria-label={label}>
      <div className="origin">
        {source}
        <span className={`badge ${state}`}>{state}</span>
      </div>
      <h3>{title}</h3>
      <p className="excerpt">{excerpt}</p>
      <ul className="topics" aria-label="Topics">
        {topics.map((topic) => <li key={topic}>{topic}</li>)}
      </ul>
      <dl>
        <div><dt>Confidence</dt><dd>{Math.round(confidence * 100)}%</dd></div>
        <div><dt>Fetched</dt><dd><Timestamp value={fetched_at} /></dd></div>
        <div><dt>Published</dt><dd><Timestamp value={published_at} /></dd></div>
      </dl>
      <p className="reason"><strong>Why it matters</strong> {whyItMatters(topics)}</p>
      <footer>
        <a href={url} target="_blank" rel="noopener noreferrer" aria-label={`Open original: ${label}`}>
          Open original <span aria-hidden="true">↗</span>
        </a>
        <label>
          <input
            type="checkbox"
            aria-label={`Compare ${label}`}
            checked={checked}
            disabled={disabled}
            onChange={onToggle}
          />
          Compare
        </label>
      </footer>
    </article>
  );
}

export function Comparison({ signals, onRemove }) {
  if (!signals.length) return null;
  return (
    <section aria-labelledby="comparison-heading" className="comparison">
      <h2 id="comparison-heading">Signal comparison</h2>
      <ul className="grid">
        {signals.map((signal) => (
          <li key={signal.id}>
            <h3>{signal.title}</h3>
            <p>{signal.source} · {Math.round(signal.confidence * 100)}% confidence</p>
            <p>{signal.topics.join(" · ")}</p>
            <p>{whyItMatters(signal.topics)}</p>
            <button aria-label={`Remove ${signal.label} from comparison`} onClick={() => onRemove(signal.id)}>
              Remove
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
