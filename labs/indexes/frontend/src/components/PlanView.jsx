import { useEffect, useRef } from "react";
import BTreeAccess from "./BTreeAccess.jsx";

export default function PlanView({ result, counterexample, columns }) {
  const heading = useRef(null);
  useEffect(() => {
    heading.current.focus();
  }, []);

  return (
    <section className="panel" aria-labelledby="plan">
      <h2 id="plan" ref={heading} tabIndex={-1}>Query plan</h2>
      <pre><code>{result.plan.join("\n")}</code></pre>
      <div className="observations">
        <div>
          <h3>Explanation</h3>
          <p>{result.explanation}</p>
          <p><strong>Rows returned:</strong> {result.rows_returned}</p>
        </div>
        <table>
          <caption>Sample timings</caption>
          <thead>
            <tr>
              <th scope="col">Sample</th>
              <th scope="col">Time (ms)</th>
            </tr>
          </thead>
          <tbody>
            {result.sample_ms.map((time, index) => (
              <tr key={index}>
                <th scope="row">{index + 1}</th>
                <td>{time}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <BTreeAccess columns={columns} planText={result.plan.join(" ")} />
      <aside>
        <h3>Counterexample</h3>
        <p>{counterexample}</p>
      </aside>
    </section>
  );
}
