const metrics = {
  cost: ["Cost", "Lower operating spend"],
  latency: ["Latency", "Faster updates and responses"],
  reliability: ["Reliability", "Better recovery from failures"],
  governance: ["Governance", "Clearer ownership and lineage"],
  complexity: ["Complexity", "Less operational work"],
};

export default function Scorecard({ scores, requirements }) {
  return (
    <section className="panel" aria-labelledby="scores">
      <h2 id="scores">Scores</h2>
      <p>These educational, rule-based scores are not universal truths. Higher is better on every scale.</p>
      <div className="scores">
        {Object.entries(metrics).map(([key, [label, explanation]]) => (
          <article key={key} aria-labelledby={`metric-${key}`}>
            <h3 id={`metric-${key}`}>{label}</h3>
            <strong>{scores[key]}<small>/100</small></strong>
            <p>{explanation}</p>
          </article>
        ))}
      </div>
      <div className="requirements">
        <table>
          <caption>Requirements</caption>
          <thead>
            <tr>
              <th scope="col">Requirement</th>
              <th scope="col">Status</th>
              <th scope="col">Explanation</th>
            </tr>
          </thead>
          <tbody>
            {requirements.map(({ requirement, status, explanation }) => (
              <tr key={requirement}>
                <th scope="row">{requirement}</th>
                <td><span className={`status ${status}`}>{status}</span></td>
                <td>{explanation}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
