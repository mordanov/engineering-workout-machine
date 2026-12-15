async function request(path, options) {
  const response = await fetch(`./api/scenarios${path}`, options);
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}));
    throw new Error(typeof detail === "string" ? detail : `HTTP ${response.status}`);
  }
  return response.json();
}

export function getScenarios(signal) {
  return request("", { signal });
}

export function runScenario(id, choices, signal) {
  return request(`/${encodeURIComponent(id)}/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scenario_id: id, choices }),
    signal,
  });
}
