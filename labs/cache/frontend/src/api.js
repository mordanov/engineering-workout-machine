async function request(path, options) {
  const response = await fetch(`./api/scenarios${path}`, options);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

export function getScenarios(signal) {
  return request("", { signal });
}

export function runScenario(settings, signal) {
  return request(`/${encodeURIComponent(settings.scenario_id)}/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(settings),
    signal,
  });
}
