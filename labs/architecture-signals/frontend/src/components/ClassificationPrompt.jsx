import { useEffect, useId, useRef, useState } from "react";
import { classifySignal } from "../api";

const disclaimer = "Educational reference, not the original author's classification.";

function Comparison({ result }) {
  const summary = `Learner classification: ${result.learner_classification}. Reference classification: ${result.reference_classification}.`;
  // The API also includes its labels and straight-apostrophe disclaimer in the explanation.
  const reason = result.explanation
    .replace(summary, "")
    .replace(/Educational reference, not the original author['’]s classification\.$/, "")
    .trim();
  return (
    <div className="comparison">
      <strong>{summary}</strong>
      <p>{reason}</p>
      <small>{disclaimer}</small>
    </div>
  );
}

export default function ClassificationPrompt({ signalId, title }) {
  const group = useId();
  const request = useRef(null);
  const [choice, setChoice] = useState("");
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => () => request.current?.abort(), []);

  async function submit(event) {
    event.preventDefault();
    if (request.current || !choice) return;
    const controller = new AbortController();
    request.current = controller;
    setPending(true);
    setError("");
    setResult(null);
    try {
      const comparison = await classifySignal(signalId, title, choice, controller.signal);
      if (!controller.signal.aborted) setResult(comparison);
    } catch (cause) {
      if (controller.signal.aborted) return;
      setError(cause.status === 409
        ? "This title changed. Refresh signals to review the updated title."
        : `Could not compare: ${cause.message}. Try again.`);
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setPending(false);
    }
  }

  return (
    <form onSubmit={submit}>
      <fieldset disabled={pending}>
        <legend>How would you classify this title?</legend>
        {["pattern", "tradeoff", "hype"].map((option) => (
          <label key={option}>
            <input
              type="radio"
              name={group}
              value={option}
              checked={choice === option}
              onChange={() => {
                setChoice(option);
                setResult(null);
                setError("");
              }}
            />
            {option}
          </label>
        ))}
      </fieldset>
      <button disabled={pending || !choice}>{pending ? "Comparing…" : "Compare classification"}</button>
      {error && <p role="alert">{error}</p>}
      <div role="status">{result && <Comparison result={result} />}</div>
    </form>
  );
}
