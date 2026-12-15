const meanings = {
  request: "Reader arrives",
  "cache-hit": "Fresh value served",
  "cache-miss": "No fresh value",
  "backend-start": "Fetch begins",
  "backend-complete": "Fetch ends",
  "cache-set": "Cache updated",
  "stale-return": "Stale value served",
  "lock-wait": "Waiting for writer",
  "lock-failed": "Lock bypassed",
  "rate-limited": "Request rejected",
};

const tickMs = 200;
const tickWidth = 100;

export default function Timeline({ events }) {
  const start = Math.floor(events[0].time_ms / tickMs) * tickMs;
  const intervals = Math.ceil((events.at(-1).time_ms - start) / tickMs);
  const rows = new Map(Object.keys(meanings).map(event => [event, { total: 0, times: new Map() }]));
  for (const { event, time_ms } of events) {
    const row = rows.get(event);
    row.total++;
    row.times.set(time_ms, (row.times.get(time_ms) ?? 0) + 1);
  }

  return (
    <section className="panel timeline">
      <h2>Event timeline</h2>
      <p id="timeline-help">Each dot marks a simulated instant. The table below lists every event.</p>
      <div className="scroll" tabIndex={0} role="region" aria-label="Timeline chart" aria-describedby="timeline-help">
        <div
          aria-hidden="true"
          className="chart"
          style={{ "--tick": `${tickWidth}px`, "--span": `${intervals * tickWidth}px` }}
        >
          <div className="axis">
            <strong>Time (ms)</strong>
            {Array.from({ length: intervals + 1 }, (_, index) => (
              <span key={index}>{start + index * tickMs}</span>
            ))}
          </div>
          {[...rows].map(([event, { total, times }]) => total > 0 && (
            <div className="lane" key={event}>
              <div className="lane-label">
                <strong>{event} × {total}</strong>
                <small>{meanings[event]}</small>
              </div>
              <div className="track">
                {[...times].map(([time, count]) => (
                  <span
                    className="dot"
                    key={time}
                    style={{ left: `${(time - start) * tickWidth / tickMs}px` }}
                    title={`${time} ms · ${count} × ${event}`}
                  />
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
      <div className="scroll event-log" tabIndex={0} role="region" aria-label="Event details">
        <table>
          <caption>All events</caption>
          <thead>
            <tr>
              <th scope="col">Time (ms)</th>
              <th scope="col">Request</th>
              <th scope="col">Event</th>
              <th scope="col">Key</th>
            </tr>
          </thead>
          <tbody>
            {events.map(({ time_ms, request_id, event, key }, index) => (
              <tr key={index}>
                <td>{time_ms}</td>
                <td>{request_id === 0 ? "0 (scheduled)" : request_id}</td>
                <td>{meanings[event]} ({event})</td>
                <td>{key}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
