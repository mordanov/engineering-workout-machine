import { useEffect, useRef, useState } from "react";
import { getScenarios, runScenario } from "./api.js";
import PlanView from "./components/PlanView.jsx";
import PredictionPrompt from "./components/PredictionPrompt.jsx";
import "./styles.css";

export default function App() {
  const [scenarios, setScenarios] = useState([]);
  const [loadError, setLoadError] = useState("");
  const [position, setPosition] = useState(0);
  const [columns, setColumns] = useState(null);
  const [rewrite, setRewrite] = useState("");
  const [prediction, setPrediction] = useState("");
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState("");
  const [result, setResult] = useState(null);
  const currentRun = useRef(null);
  const selector = useRef(null);
  const scenario = scenarios[position];

  useEffect(() => {
    const controller = new AbortController();
    getScenarios(controller.signal)
      .then((catalog) => {
        if (controller.signal.aborted) return;
        if (!catalog.length) throw new Error("No scenarios available.");
        setScenarios(catalog);
      })
      .catch((error) => {
        if (!controller.signal.aborted) setLoadError(error.message);
      });

    return () => {
      controller.abort();
      currentRun.current?.abort();
    };
  }, []);

  function clearObservation() {
    setResult(null);
    setRunError("");
  }

  function reset(nextPosition) {
    currentRun.current?.abort();
    currentRun.current = null;
    setRunning(false);
    clearObservation();
    setPosition(nextPosition);
    setColumns(null);
    setRewrite("");
    setPrediction("");
    selector.current.focus();
  }

  async function run(event) {
    event.preventDefault();
    if (currentRun.current || !prediction.trim()) return;
    const controller = new AbortController();
    currentRun.current = controller;
    setRunning(true);
    clearObservation();
    try {
      const observation = await runScenario(scenario.id, {
        index: columns ? { columns } : null,
        rewrite_id: rewrite || null,
      }, controller.signal);
      if (!controller.signal.aborted) setResult(observation);
    } catch (error) {
      if (!controller.signal.aborted) setRunError(error.message);
    } finally {
      if (!controller.signal.aborted) {
        currentRun.current = null;
        setRunning(false);
      }
    }
  }

  if (loadError) return <main><p role="alert">Lab unavailable: {loadError}</p></main>;
  if (!scenario) return <main><p role="status">Loading Index Lab…</p></main>;

  return (
    <main>
      <header>
        <a href="../">← All labs</a>
        <h1>Index Lab</h1>
        <p>Predict how SQLite will find the rows, then compare your prediction with the query plan.</p>
      </header>

      <section className="panel">
        <label htmlFor="scenario">Scenario</label>
        <select id="scenario" ref={selector} value={scenario.id}
          onChange={(event) => reset(event.target.selectedIndex)}>
          {scenarios.map(({ id, title }) => <option key={id} value={id}>{title}</option>)}
        </select>
        <div>
          <strong>Scenario {position + 1} of {scenarios.length}</strong>
          <p>{scenario.objective}</p>
        </div>
        <form onSubmit={run} onChange={clearObservation}>
          <fieldset disabled={running}>
            <legend>Index columns</legend>
            <div className="options">
              <label>
                <input type="radio" name="index" checked={!columns} onChange={() => setColumns(null)} />
                No index
              </label>
              {scenario.options.map((option) => (
                <label key={option.join(",")}>
                  <input type="radio" name="index" checked={columns === option}
                    onChange={() => setColumns(option)} />
                  <code>{option.join(" / ")}</code>
                </label>
              ))}
            </div>
          </fieldset>
          {scenario.rewrites.length > 0 && (
            <div>
              <label htmlFor="rewrite">Query rewrite</label>
              <select id="rewrite" disabled={running} value={rewrite}
                onChange={(event) => setRewrite(event.target.value)}>
                <option value="">Original query</option>
                {scenario.rewrites.map((id) => <option key={id} value={id}>{id}</option>)}
              </select>
            </div>
          )}
          <PredictionPrompt prompt={scenario.prediction} value={prediction}
            onChange={setPrediction} disabled={running} />
          <button type="submit" disabled={running || !prediction.trim()}>
            {running ? "Running…" : "Run"}
          </button>
        </form>
        {running && <p role="status">Collecting query plan and sample timings…</p>}
        {runError && <p role="alert">Run failed: {runError}</p>}
      </section>

      {result && <PlanView result={result} counterexample={scenario.counterexample} columns={columns} />}
      <footer>
        <button type="button" onClick={() => reset(position)}>Reset</button>
        {scenarios.length > 1 && (
          <button type="button" onClick={() => reset((position + 1) % scenarios.length)}>
            Next scenario
          </button>
        )}
      </footer>
    </main>
  );
}
