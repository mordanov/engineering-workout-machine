"""All readers arrive at the nominal TTL, independently of per-key expiry.

Each key with duplicate concurrent fetches counts as one stampede. Latencies use
nearest ranks across all readers, including immediate hits, stale returns and
rejections (zero simulated milliseconds). A stale lookup is a freshness miss.
Hit/miss totals describe the burst; backend load also includes scheduled work.
"""

from collections import Counter
from itertools import accumulate
from random import Random

from app.cache_contracts import CacheObservation, SimulationRequest, TimelineEvent

_CALLS_PER_SECOND = 5
_EXPLANATIONS = {
    "none": "Every reader of an expired key fetches its own copy from the backend.",
    "single-writer": "One writer per key fetches fresh data. Other readers wait for it.",
    "stale-while-revalidate": (
        "Readers get stale data immediately while one writer per key refreshes it."
    ),
    "ttl-jitter": (
        "Keys with extended TTLs serve fresh hits during the burst. One scheduled "
        "lookup per extended key shows its later miss and backend load."
    ),
    "proactive-refresh": (
        "A refresh starts up to one backend latency before expiry. "
        "Readers wait only if it runs late."
    ),
    "rate-limit": (
        f"Only {_CALLS_PER_SECOND} misses per second reach the backend across all keys. "
        "Excess requests are rejected."
    ),
}


def simulate(request: SimulationRequest) -> CacheObservation:
    """Run one expiry wave. Request zero denotes scheduled work, not a reader."""
    rng = Random(20251215)
    keys = [f"key-{i + 1}" for i in range(min(request.hot_keys, request.concurrency))]
    rng.shuffle(keys)
    strategy = request.strategy
    ttl = request.ttl_ms
    latency = request.backend_latency_ms
    explanation = _EXPLANATIONS[strategy]
    if strategy == "stale-while-revalidate" and not request.stale_allowed:
        strategy = "single-writer"
        explanation = "Stale data is forbidden. Readers wait for one writer per key."
    lock_failed = request.lock_failure and strategy in (
        "single-writer",
        "stale-while-revalidate",
    )
    if lock_failed:
        explanation = "The lock failed open. Readers bypass it and fetch independently."

    # Keep the same round-robin readers; jitter assigns keys to distinct expiry slots.
    expiry = dict.fromkeys(keys, ttl)
    if strategy == "ttl-jitter":
        slots = rng.sample(range(len(keys)), len(keys))
        expiry = {key: ttl + slot * ttl // len(keys) for key, slot in zip(keys, slots)}

    events = []
    latencies = []
    refresh_end = {}
    window_calls = Counter()

    def emit(name, time_ms, reader, key):
        events.append(
            TimelineEvent(time_ms=time_ms, request_id=reader, event=name, key=key)
        )

    def fetch(start, reader, key):
        end = start + latency
        emit("backend-start", start, reader, key)
        emit("backend-complete", end, reader, key)
        emit("cache-set", end, reader, key)
        return end

    if strategy == "proactive-refresh":
        for key in keys:
            refresh_end[key] = fetch(max(0, ttl - latency), 0, key)

    for index in range(request.concurrency):
        reader = index + 1
        key = keys[index % len(keys)]
        now = ttl
        emit("request", now, reader, key)
        if now < expiry[key] or (key in refresh_end and refresh_end[key] <= now):
            emit("cache-hit", now, reader, key)
            latencies.append(0)
            continue

        emit("cache-miss", now, reader, key)
        if strategy == "rate-limit":
            window = now // 1000
            if window_calls[window] >= _CALLS_PER_SECOND:
                emit("rate-limited", now, reader, key)
                latencies.append(0)
                continue
            window_calls[window] += 1

        if lock_failed:
            emit("lock-failed", now, reader, key)
        elif strategy in (
            "single-writer",
            "stale-while-revalidate",
            "proactive-refresh",
        ):
            if key not in refresh_end:
                refresh_end[key] = fetch(now, reader, key)
            elif strategy != "stale-while-revalidate":
                emit("lock-wait", now, reader, key)

            if strategy == "stale-while-revalidate":
                emit("stale-return", now, reader, key)
                latencies.append(0)
            else:
                latencies.append(refresh_end[key] - now)
            continue

        latencies.append(fetch(now, reader, key) - now)

    for key, expires_at in expiry.items():
        if expires_at > ttl:
            emit("cache-miss", expires_at, 0, key)
            fetch(expires_at, 0, key)

    return _observe(events, latencies, explanation)


def _observe(
    events: list[TimelineEvent], latencies: list[int], explanation: str
) -> CacheObservation:
    events.sort(key=lambda event: (event.time_ms, event.request_id, event.event))
    counts = Counter(event.event for event in events)
    calls_by_key = Counter()
    # Combine simultaneous starts and completions so a call occupies [start, end).
    changes = Counter()
    for event in events:
        if event.event == "backend-start":
            calls_by_key[event.key] += 1
            changes[event.time_ms] += 1
        elif event.event == "backend-complete":
            changes[event.time_ms] -= 1

    latencies.sort()
    return CacheObservation(
        events=events,
        cache_hits=counts["cache-hit"],
        cache_misses=len(latencies) - counts["cache-hit"],
        stale_responses=counts["stale-return"],
        backend_calls=counts["backend-start"],
        peak_backend_concurrency=max(accumulate(changes.values())),
        p50_latency_ms=latencies[(len(latencies) * 50 - 1) // 100],
        p95_latency_ms=latencies[(len(latencies) * 95 - 1) // 100],
        # With one expiry wave per key, duplicate calls always overlap.
        # Multiple waves would require tracking overlap explicitly per key.
        stampedes=sum(calls > 1 for calls in calls_by_key.values()),
        explanation=explanation,
    )
