async function request(path, { signal, method = "GET", timeoutMs = 12_000 }) {
  const deadline = new AbortController();
  const combined = signal ? AbortSignal.any([signal, deadline.signal]) : deadline.signal;
  const timer = setTimeout(() => deadline.abort(new Error("Request timed out")), timeoutMs);
  try {
    const response = await fetch(`./api/${path}`, { method, signal: combined });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } catch (error) {
    combined.throwIfAborted();
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

export async function loadChannel(signal) {
  const [signals, sources] = await Promise.allSettled([
    request("signals", { signal }),
    request("refresh-status", { signal }),
  ]);
  const errors = [];
  if (signals.status === "rejected") errors.push(`Signals: ${signals.reason.message}`);
  if (sources.status === "rejected") errors.push(`Source status: ${sources.reason.message}`);
  return {
    signals: signals.value ?? [],
    sources: sources.value ?? [],
    error: errors.join(" · "),
  };
}

export function refreshChannel(signal) {
  // Allow two backend attempts (5s connect + 10s read each) and response overhead.
  return request("refresh", { method: "POST", signal, timeoutMs: 35_000 });
}
