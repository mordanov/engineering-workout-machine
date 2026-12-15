async function request(path, { method = "GET", body, signal, timeout = 12_000 } = {}) {
  const deadline = new AbortController();
  const timer = setTimeout(() => deadline.abort(new Error("Request timed out")), timeout);
  const combined = signal ? AbortSignal.any([signal, deadline.signal]) : deadline.signal;
  try {
    const response = await fetch(`./api/${path}`, {
      method,
      signal: combined,
      headers: body && { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      const error = new Error(`HTTP ${response.status}`);
      error.status = response.status;
      throw error;
    }
    return await response.json();
  } catch (error) {
    combined.throwIfAborted();
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

export async function loadChannel(signal) {
  const [cards, status] = await Promise.allSettled([
    request("signals", { signal }),
    request("refresh-status", { signal }),
  ]);
  return {
    signals: cards.value ?? [],
    error: cards.status === "rejected" ? `Could not load signals: ${cards.reason.message}` : null,
    status: status.value ?? { state: "unknown", error: status.reason?.message },
  };
}

export function refreshChannel(signal) {
  return request("refresh", { method: "POST", signal, timeout: 35_000 });
}

export function classifySignal(id, title, classification, signal) {
  return request("classifications", {
    method: "POST",
    body: { signal_id: id, expected_title: title, classification },
    signal,
  });
}
