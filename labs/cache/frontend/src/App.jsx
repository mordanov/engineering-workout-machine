import { useEffect, useRef, useState } from "react";
import { getScenarios, runScenario } from "./api";
import CacheState from "./components/CacheState";
import MetricStrip from "./components/MetricStrip";
import Timeline from "./components/Timeline";
import "./styles.css";

const inputs = [
  ["concurrency", "Concurrency", 1, 100],
  ["ttl_ms", "TTL (ms)", 100, 10000],
  ["backend_latency_ms", "Backend latency (ms)", 10, 5000],
  ["hot_keys", "Hot keys", 1, 5],
];

const strategies = [
  "none",
  "single-writer",
  "stale-while-revalidate",
  "ttl-jitter",
  "proactive-refresh",
  "rate-limit",
];

const toggles = [
  ["stale_allowed", "Stale allowed", ["stale-while-revalidate"]],
  ["lock_failure", "Lock failure", ["single-writer", "stale-while-revalidate"]],
];

function Comparison({ baseline, current, settings }) {
  const changes = [
    ...inputs.map(([field, label]) => [label, baseline.settings[field], settings[field] || "—"]),
    ...toggles.map(([field, label, supported]) => {
      const value = config => {
        if (!supported.includes(config.strategy)) return "Not used";
        return config[field] ? "Yes" : "No";
      };
      return [label, value(baseline.settings), value(settings)];
    }),
  ].filter(([, before, after]) => before !== after);

  return (
    <section className="panel">
      <table className="comparison">
        <caption>Strategy comparison</caption>
        <thead>
          <tr>
            <th scope="col">Setting / metric</th>
            <th scope="col">Baseline: {baseline.settings.strategy}</th>
            <th scope="col">{current ? "Current" : "Next run"}: {settings.strategy}</th>
          </tr>
        </thead>
        <tbody>
          {changes.map(([label, before, after]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td>{before}</td>
              <td>{after}</td>
            </tr>
          ))}
          <tr>
            <th scope="row">p95</th>
            <td>{baseline.observation.p95_latency_ms} ms</td>
            <td>{current ? `${current.observation.p95_latency_ms} ms` : "—"}</td>
          </tr>
          <tr>
            <th scope="row">Backend calls</th>
            <td>{baseline.observation.backend_calls}</td>
            <td>{current?.observation.backend_calls ?? "—"}</td>
          </tr>
          <tr>
            <th scope="row">Stampedes</th>
            <td>{baseline.observation.stampedes}</td>
            <td>{current?.observation.stampedes ?? "—"}</td>
          </tr>
        </tbody>
      </table>
    </section>
  );
}

function Experiment({ scenario }) {
  const [settings, setSettings] = useState(scenario.default_request);
  const [prediction, setPrediction] = useState("");
  const [baseline, setBaseline] = useState(null);
  const [current, setCurrent] = useState(null);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const active = useRef(null);

  useEffect(() => () => active.current?.abort(), []);

  function invalidate() {
    active.current?.abort();
    setPending(false);
    setError("");
    setCurrent(null);
  }

  function reset() {
    invalidate();
    setBaseline(null);
    setSettings(scenario.default_request);
    setPrediction("");
  }

  function change(field, value) {
    invalidate();
    setSettings({ ...settings, [field]: value });
  }

  async function run(event) {
    event.preventDefault();
    if (pending || !prediction.trim()) return;
    const controller = new AbortController();
    active.current = controller;
    setPending(true);
    setError("");
    try {
      const observation = await runScenario(settings, controller.signal);
      if (!controller.signal.aborted) {
        const result = { settings, observation, prediction };
        setBaseline(first => first ?? result);
        setCurrent(result);
      }
    } catch (cause) {
      if (!controller.signal.aborted) setError(cause.message);
    } finally {
      if (!controller.signal.aborted) setPending(false);
    }
  }

  return (
    <>
      <form className="panel experiment" onSubmit={run}>
        <fieldset>
          <legend>Workload</legend>
          <div className="inputs">
            {inputs.map(([field, label, min, max]) => (
              <label key={field}>
                {label}
                <input
                  type="number"
                  required
                  min={min}
                  max={max}
                  value={settings[field]}
                  onChange={({ target }) => change(field, target.value === "" ? "" : target.valueAsNumber)}
                />
              </label>
            ))}
          </div>
          <label>
            Strategy
            <select value={settings.strategy} onChange={e => change("strategy", e.target.value)}>
              {strategies.map(strategy => <option key={strategy}>{strategy}</option>)}
            </select>
          </label>
          <div className="toggles">
            {toggles.map(([field, label, supported]) => (
              <label key={field}>
                <input
                  type="checkbox"
                  disabled={!supported.includes(settings.strategy)}
                  checked={settings[field]}
                  onChange={e => change(field, e.target.checked)}
                />
                {label}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="prediction">
          <h2>Predict the outcome</h2>
          <p id="question">{scenario.prediction_question}</p>
          <label>
            Your prediction
            <textarea
              required
              rows={3}
              aria-describedby="question"
              value={prediction}
              disabled={pending}
              onChange={e => setPrediction(e.target.value)}
            />
          </label>
          <div className="actions">
            <button type="submit" disabled={pending || !prediction.trim()}>
              {pending ? "Running…" : "Run"}
            </button>
            <button type="button" onClick={reset}>Reset</button>
          </div>
          {error && <p role="alert">Run failed: {error}. Try again.</p>}
        </div>
      </form>
      {baseline && current !== baseline && (
        <Comparison baseline={baseline} current={current} settings={settings} />
      )}
      {current && (
        <>
          <section className="panel" aria-labelledby="observations">
            <h2 id="observations">Observations</h2>
            <p role="status">{current.observation.explanation}</p>
            <MetricStrip observation={current.observation} />
            <p><strong>You predicted:</strong> {current.prediction}</p>
            <p><strong>Counterexample:</strong> {scenario.counterexample}</p>
            <p>The first run is your baseline. Change a setting and run again to compare. Reset clears the baseline.</p>
          </section>
          <CacheState events={current.observation.events} />
          <Timeline events={current.observation.events} />
        </>
      )}
    </>
  );
}

export default function App() {
  const [scenarios, setScenarios] = useState([]);
  const [index, setIndex] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    getScenarios(controller.signal)
      .then(catalog => {
        if (!controller.signal.aborted) setScenarios(catalog);
      })
      .catch(cause => {
        if (!controller.signal.aborted) setError(cause.message);
      });
    return () => controller.abort();
  }, []);

  const scenario = scenarios[index];
  if (error) return <main><p role="alert">Lab unavailable: {error}</p></main>;
  if (!scenario) return <main><p role="status">Loading Cache Lab…</p></main>;

  return (
    <main>
      <header>
        <a href="../">← All labs</a>
        <h1>Cache Lab</h1>
        <p>Compare freshness, latency and backend load when readers arrive together.</p>
      </header>
      <section className="panel scenario">
        <label>
          Scenario
          <select value={scenario.id} onChange={e => setIndex(e.target.selectedIndex)}>
            {scenarios.map(item => <option key={item.id}>{item.id}</option>)}
          </select>
        </label>
        <div>
          <strong>Scenario {index + 1} of {scenarios.length}</strong>
          <p>{scenario.objective}</p>
        </div>
      </section>
      <Experiment key={scenario.id} scenario={scenario} />
    </main>
  );
}
