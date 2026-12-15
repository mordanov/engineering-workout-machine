import { useId } from "react";
import ClassificationPrompt from "./ClassificationPrompt";
import { SignalTime } from "./FreshnessBanner";

function ExternalLink({ href, children }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {children} <span aria-hidden="true">↗</span>
    </a>
  );
}

export default function ArchitectureSignalCard({ signal, status }) {
  const titleId = useId();
  const retained = Date.parse(signal.fetched_at) < Date.parse(status?.fetched_at);
  const state = retained ? "stale" : status?.state ?? "unknown";
  return (
    <article aria-labelledby={titleId}>
      <div className="source">
        <ExternalLink href="https://deararchitects.xyz/">{signal.source}</ExternalLink>
        <span data-state={state}>
          {retained ? "Stale snapshot" : state === "fresh" ? "Fresh" : state}
        </span>
      </div>
      <h3 id={titleId}><ExternalLink href={signal.url}>{signal.title}</ExternalLink></h3>
      <p className="issue">
        {signal.issue_title && <>{signal.issue_title} · </>}
        <ExternalLink href={signal.issue_url}>Issue preview</ExternalLink>
      </p>
      <div className="dates">
        {signal.published_at && <span>Published <SignalTime value={signal.published_at} /></span>}
        <span>Fetched <SignalTime value={signal.fetched_at} /></span>
      </div>
      <div className="topics">
        {signal.topics.map((topic) => <span key={topic}>{topic}</span>)}
        <small>{Math.round(signal.categorization_confidence * 100)}% confidence</small>
      </div>
      <ClassificationPrompt signalId={signal.id} title={signal.title} />
    </article>
  );
}
