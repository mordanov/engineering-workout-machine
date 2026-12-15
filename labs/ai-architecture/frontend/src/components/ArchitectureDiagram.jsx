function layout(nodes, edges) {
  const positions = new Map();
  let remaining = nodes;
  let y = 40;
  while (remaining.length) {
    const ready = remaining.filter(({ id }) =>
      edges.every(([from, to]) => to !== id || positions.has(from)),
    );
    const row = ready.length ? ready : remaining;
    row.forEach((node, index) => {
      const x = (index + 0.5) * (480 / row.length);
      positions.set(node.id, { ...node, x, y });
    });
    remaining = remaining.filter(({ id }) => !positions.has(id));
    y += 120;
  }
  return { positions, height: y - 80 };
}

function concernName({ group }) {
  const name = group?.trim().replaceAll("_", " ");
  return name ? name[0].toUpperCase() + name.slice(1) : "Ungrouped";
}

export default function ArchitectureDiagram({ nodes, edges }) {
  const { positions, height } = layout(nodes, edges);
  const connected = new Set(edges.flat());
  const groups = Object.groupBy(nodes, concernName);

  return (
    <figure className="panel diagram" aria-labelledby="diagram-title">
      <figcaption><h2 id="diagram-title">Architecture diagram</h2></figcaption>
      <div className="diagram-viewport" role="region" aria-label="Visual diagram" tabIndex={0}>
        <svg viewBox={`0 0 480 ${height}`} aria-hidden="true">
          <defs>
            <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto">
              <path d="M 0 0 L 10 5 L 0 10 Z" fill="currentColor" />
            </marker>
          </defs>
          {edges.map(([from, to]) => {
            const source = positions.get(from);
            const target = positions.get(to);
            return (
              <line
                key={`${from}:${to}`}
                x1={source.x} y1={source.y + 34}
                x2={target.x} y2={target.y - 36}
                stroke="currentColor" strokeWidth="2.5" markerEnd="url(#arrow)"
              />
            );
          })}
          {[...positions.values()].map((node) => (
            <g key={node.id} transform={`translate(${node.x}, ${node.y})`} textAnchor="middle">
              <rect x="-112" y="-34" width="224" height="68" rx="10" />
              <text y="-7">{concernName(node)}</text>
              <text y="16">{node.label}</text>
            </g>
          ))}
        </svg>
      </div>
      <details>
        <summary>Architecture as text</summary>
        <h3 id="components">Components by concern</h3>
        <ul aria-labelledby="components">
          {Object.entries(groups).map(([concern, members]) => (
            <li key={concern}>
              <strong>{concern}:</strong>{" "}
              {members.map(({ id, label }) => connected.has(id) ? label : `${label} (standalone)`).join(", ")}
            </li>
          ))}
        </ul>
        {edges.length > 0 && (
          <>
            <h3 id="connections">Connections</h3>
            <ul aria-labelledby="connections">
              {edges.map(([from, to]) => (
                <li key={`${from}:${to}`}>{positions.get(from).label} to {positions.get(to).label}</li>
              ))}
            </ul>
          </>
        )}
      </details>
    </figure>
  );
}
