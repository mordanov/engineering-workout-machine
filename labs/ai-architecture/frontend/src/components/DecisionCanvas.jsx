import { useEffect, useRef, useState } from "react";
import { runScenario } from "../api.js";
import ArchitectureDiagram from "./ArchitectureDiagram.jsx";
import Scorecard from "./Scorecard.jsx";

// The catalog lists only defaults. These alternatives mirror OPTION_EFFECTS in app/scoring.py.
const options = {
  batch_ingestion: { "managed-batch": "Managed batch", "scheduled-scripts": "Scheduled scripts" },
  stream_ingestion: { "event-stream": "Event stream", "micro-batch": "Micro-batch" },
  raw_storage: { lake: "Raw data lake", "staging-tables": "Latest staging tables" },
  processing: { "orchestrated-jobs": "Orchestrated jobs", "sql-jobs": "Scheduled SQL jobs" },
  analytical_serving: { warehouse: "Analytics warehouse", "lake-query": "On-demand lake queries" },
  feature_serving: { "online-store": "Online feature store", "embedded-features": "Model-local features" },
  model_serving: { "realtime-api": "Real-time forecast API", "forecast-table": "Precomputed forecasts" },
  governance: { "catalog-lineage": "Catalog and lineage", "local-schemas": "Local schemas" },
  observability: { "pipeline-slis": "Pipeline SLIs", "job-logs": "Job logs" },
};

export default function DecisionCanvas({ scenario }) {
  const [prediction, setPrediction] = useState("");
  const [selected, setSelected] = useState(() =>
    Object.fromEntries(scenario.default_choices.map(({ concern, option }) => [concern, option])),
  );
  const [{ running, error, observation }, setRun] = useState({});
  const active = useRef(null);
  useEffect(() => () => active.current?.abort(), []);

  function resetRun() {
    active.current?.abort();
    setRun({});
  }

  async function submit(event) {
    event.preventDefault();
    if (running || !prediction.trim()) return;
    const controller = new AbortController();
    active.current = controller;
    setRun({ running: true });
    const choices = scenario.required_concerns.map((concern) => ({ concern, option: selected[concern] }));
    try {
      const result = await runScenario(scenario.id, choices, controller.signal);
      if (!controller.signal.aborted) setRun({ observation: result });
    } catch (cause) {
      if (!controller.signal.aborted) setRun({ error: cause.message });
    }
  }

  return (
    <>
      <form className="panel" onSubmit={submit} onChange={resetRun}>
        <div className="controls">
          <div>
            <h2>1. Predict the outcome</h2>
            <p id="question">{scenario.prediction_question}</p>
            <label>
              Your prediction
              <textarea
                required
                rows={4}
                aria-describedby="question"
                placeholder="I expect … because …"
                value={prediction}
                onChange={(event) => setPrediction(event.target.value)}
              />
            </label>
          </div>
          <div>
            <h2>2. Choose components</h2>
            <p>Start with the defaults or change one choice to test your prediction.</p>
            <div className="choices">
              {scenario.required_concerns.map((concern) => (
                <label key={concern}>
                  {concern[0].toUpperCase() + concern.slice(1).replaceAll("_", " ")}
                  <select
                    required
                    value={selected[concern]}
                    onChange={(event) => setSelected({ ...selected, [concern]: event.target.value })}
                  >
                    {Object.entries(options[concern]).map(([id, label]) => (
                      <option key={id} value={id}>{label}</option>
                    ))}
                  </select>
                </label>
              ))}
            </div>
          </div>
        </div>
        <div className="run">
          <button type="submit" disabled={running || !prediction.trim()}>Run scenario</button>
          {running && <span role="status">Running scenario…</span>}
          {error && <span role="alert">Could not run scenario: {error}</span>}
          {!prediction.trim() && <span>Enter a prediction to run the scenario.</span>}
          {observation && <span role="status">Compare the observations below with your prediction.</span>}
        </div>
      </form>
      {observation && (
        <>
          <Scorecard scores={observation.scores} requirements={observation.requirements} />
          <div className="analysis">
            <ArchitectureDiagram nodes={observation.nodes} edges={observation.edges} />
            <section className="panel">
              <h2>Tradeoffs</h2>
              <ul>
                {observation.tradeoffs.map((tradeoff) => <li key={tradeoff}>{tradeoff}</li>)}
              </ul>
              <h3>Counterexample</h3>
              <p>{scenario.counterexample}</p>
            </section>
          </div>
        </>
      )}
    </>
  );
}
