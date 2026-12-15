async function request(path, options) {
  const response = await fetch(path, options);
  let body;
  try {
    body = await response.json();
  } catch (error) {
    if (!(error instanceof SyntaxError)) throw error;
    throw new Error(response.ok ? "Expected a JSON response." : `HTTP ${response.status}`);
  }

  if (!response.ok || body?.error || body?.detail) {
    const detail = body?.detail ?? body?.error;
    const message = Array.isArray(detail)
      ? detail.map((issue) => issue.msg).join("; ")
      : detail?.message ?? detail;
    throw new Error(message || `HTTP ${response.status}`);
  }
  return body;
}

export function getScenarios(signal) {
  return request("./api/scenarios", { signal });
}

export function runScenario(scenarioId, { index, rewrite_id }, signal) {
  return request(`./api/scenarios/${encodeURIComponent(scenarioId)}/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scenario_id: scenarioId, index, rewrite_id }),
    signal,
  });
}
