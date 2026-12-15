import { useEffect, useState } from "react";
import { getScenarios } from "./api.js";
import DecisionCanvas from "./components/DecisionCanvas.jsx";
import "./styles.css";

export default function App() {
  const [catalog, setCatalog] = useState(null);
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    getScenarios(controller.signal)
      .then((scenarios) => {
        if (controller.signal.aborted) return;
        if (!scenarios.length) throw new Error("No scenarios available.");
        setCatalog(scenarios);
      })
      .catch((cause) => {
        if (!controller.signal.aborted) setError(cause.message);
      });
    return () => controller.abort();
  }, []);

  const scenario = catalog?.find(({ id }) => id === selected) ?? catalog?.[0];
  const position = catalog ? catalog.findIndex(({ id }) => id === scenario?.id) : -1;

  return (
    <main>
      <header>
        <a href="../">← All labs</a>
        <span className="eyebrow">Decision canvas</span>
        <h1>AI Architecture Faculty</h1>
      </header>
      {error && <p role="alert">Lab unavailable: {error}</p>}
      {!catalog && !error && <p role="status">Loading scenarios…</p>}
      {scenario && (
        <>
          <section className="brief panel" aria-label="Scenario brief">
            <label>
              Scenario
              <select value={scenario.id} onChange={(event) => setSelected(event.target.value)}>
                {catalog.map(({ id }) => (
                  <option key={id} value={id}>{id.replaceAll("-", " ").replace("mvp", "MVP")}</option>
                ))}
              </select>
            </label>
            <div>
              <strong>Scenario {position + 1} of {catalog.length}</strong>
              <h2>{scenario.objective}</h2>
              <p>{scenario.context}</p>
            </div>
          </section>
          <DecisionCanvas key={scenario.id} scenario={scenario} />
        </>
      )}
    </main>
  );
}
