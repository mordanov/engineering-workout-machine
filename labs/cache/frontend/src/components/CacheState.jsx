const stateByEvent = {
  "cache-hit": "fresh",
  "cache-set": "fresh",
  "stale-return": "stale",
  "cache-miss": "empty",
};

export default function CacheState({ events }) {
  const keys = new Map();
  for (const { key, event, time_ms } of events) {
    if (!keys.has(key)) keys.set(key, { state: "empty" });
    const state = stateByEvent[event];
    const lastTime = keys.get(key).time;
    if (state && (lastTime === undefined || time_ms >= lastTime)) {
      keys.set(key, { state, event, time: time_ms });
    }
  }

  return (
    <section className="panel">
      <table>
        <caption>Current cache state</caption>
        <thead>
          <tr>
            <th scope="col">Key</th>
            <th scope="col">State</th>
            <th scope="col">Last cache event</th>
            <th scope="col">Time (ms)</th>
          </tr>
        </thead>
        <tbody>
          {[...keys].map(([key, { state, event, time }]) => (
            <tr key={key}>
              <th scope="row">{key}</th>
              <td>{state}</td>
              <td>{event ?? "—"}</td>
              <td>{time ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
