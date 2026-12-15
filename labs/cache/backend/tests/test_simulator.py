from collections import Counter

import pytest
from pydantic import ValidationError

from app.cache_contracts import CacheObservation, SimulationRequest
from app.simulator import simulate


def workload(strategy, **controls):
    return SimulationRequest(
        scenario_id="expiry-stampede", strategy=strategy, **controls
    )


def events(observation, name):
    return [event for event in observation.events if event.event == name]


def test_single_writer_prevents_duplicate_backend_calls():
    request = workload("single-writer", concurrency=40, backend_latency_ms=400)
    result = simulate(request)

    assert result.backend_calls == result.peak_backend_concurrency == 1
    assert result.stampedes == 0
    assert result.p95_latency_ms >= 400
    assert len(events(result, "lock-wait")) == 39


def test_unprotected_expiry_sends_all_synchronized_misses_to_backend():
    request = workload("none", concurrency=40, ttl_ms=1200, backend_latency_ms=550)
    result = simulate(request)

    assert isinstance(result, CacheObservation)
    assert result.cache_hits == 0
    assert (
        result.cache_misses
        == result.backend_calls
        == result.peak_backend_concurrency
        == 40
    )
    assert result.stampedes == 1
    assert result.p50_latency_ms == result.p95_latency_ms == 550
    for name in (
        "request",
        "cache-miss",
        "backend-start",
        "backend-complete",
        "cache-set",
    ):
        entries = events(result, name)
        assert len({event.request_id for event in entries}) == 40
        expected_time = 1750 if name in ("backend-complete", "cache-set") else 1200
        assert {event.time_ms for event in entries} == {expected_time}


def test_writers_are_independent_and_load_is_balanced_across_keys():
    result = simulate(workload("single-writer", concurrency=11, hot_keys=3))

    requests = Counter(event.key for event in events(result, "request"))
    assert sorted(requests.values()) == [3, 4, 4]
    assert {event.key for event in events(result, "backend-start")} == set(requests)
    assert result.backend_calls == result.peak_backend_concurrency == 3
    assert result.stampedes == 0


def test_swr_returns_stale_without_waiting_for_refresh():
    result = simulate(
        workload("stale-while-revalidate", concurrency=20, backend_latency_ms=800)
    )

    assert result.stale_responses == len(events(result, "stale-return")) == 20
    assert result.backend_calls == 1
    assert result.stampedes == 0
    assert result.p95_latency_ms < 800
    assert (
        max(e.time_ms for e in events(result, "stale-return"))
        < events(result, "cache-set")[0].time_ms
    )


def test_swr_blocks_behind_one_writer_when_stale_is_disallowed():
    request = workload(
        "stale-while-revalidate",
        concurrency=20,
        backend_latency_ms=800,
        stale_allowed=False,
    )
    result = simulate(request)

    assert result.stale_responses == 0
    assert not events(result, "stale-return")
    assert result.backend_calls == 1
    assert len(events(result, "lock-wait")) == 19
    assert result.p95_latency_ms >= 800


def test_jitter_changes_freshness_not_the_request_burst():
    controls = {
        "concurrency": 40,
        "hot_keys": 5,
        "ttl_ms": 1000,
        "backend_latency_ms": 400,
    }
    synchronized = simulate(workload("none", **controls))
    jittered = simulate(workload("ttl-jitter", **controls))

    arrivals = events(jittered, "request")
    assert arrivals == events(synchronized, "request")
    assert {event.time_ms for event in arrivals} == {controls["ttl_ms"]}
    assert jittered.cache_hits + jittered.cache_misses == len(arrivals)
    assert 0 < jittered.cache_misses < synchronized.cache_misses
    assert jittered.backend_calls < synchronized.backend_calls
    assert jittered.peak_backend_concurrency < synchronized.peak_backend_concurrency
    assert jittered.stampedes == 1


def test_jittered_keys_serve_fresh_data_then_miss_at_distinct_later_expiries():
    request = workload("ttl-jitter", concurrency=40, hot_keys=5, ttl_ms=750)
    result = simulate(request)

    fresh = {event.key for event in events(result, "cache-hit")}
    misses = events(result, "cache-miss")
    assert len(fresh) == 4
    assert fresh.isdisjoint(event.key for event in misses if event.time_ms == 750)
    later = [(event.key, event.time_ms) for event in misses if event.time_ms > 750]
    assert {key for key, _ in later} == fresh
    assert len({time for _, time in later}) == len(fresh)
    assert later == [
        (event.key, event.time_ms)
        for event in events(result, "backend-start")
        if event.time_ms > 750
    ]


def test_jitter_does_not_hide_backend_calls_still_in_flight():
    result = simulate(
        workload("ttl-jitter", concurrency=20, hot_keys=4, backend_latency_ms=5000)
    )
    assert result.peak_backend_concurrency == result.backend_calls == 8


@pytest.mark.parametrize("latency,expected_peak", [(200, 8), (201, 9)])
def test_jitter_overlaps_the_next_expiry_only_after_200_ms(latency, expected_peak):
    request = workload(
        "ttl-jitter",
        concurrency=40,
        hot_keys=5,
        ttl_ms=1000,
        backend_latency_ms=latency,
    )
    result = simulate(request)

    assert result.cache_hits == 32
    assert result.cache_misses == 8
    assert result.backend_calls == 12
    assert result.peak_backend_concurrency == expected_peak
    assert result.stampedes == 1
    assert result.p50_latency_ms == 0
    assert result.p95_latency_ms == latency


def test_proactive_refresh_starts_before_expiry_and_turns_burst_into_hits():
    request = workload(
        "proactive-refresh", concurrency=40, ttl_ms=1000, backend_latency_ms=400
    )
    result = simulate(request)

    assert events(result, "backend-start")[0].time_ms < request.ttl_ms
    assert events(result, "cache-set")[0].time_ms <= request.ttl_ms
    assert result.backend_calls == 1
    assert result.cache_hits == 40
    assert result.cache_misses == result.stampedes == 0
    assert result.p95_latency_ms < 400


def test_proactive_refresh_too_slow_for_ttl_cannot_claim_fresh_hits():
    request = workload("proactive-refresh", ttl_ms=100, backend_latency_ms=600)
    result = simulate(request)

    assert min(event.time_ms for event in result.events) >= 0
    assert result.backend_calls == 1
    assert result.cache_hits == 0
    assert result.p95_latency_ms >= 500


def test_rate_limit_bounds_total_backend_work_across_keys_and_reports_rejections():
    result = simulate(workload("rate-limit", concurrency=80, hot_keys=3))

    assert result.backend_calls == result.peak_backend_concurrency == 5
    assert len(events(result, "rate-limited")) == 75
    assert len(events(result, "cache-set")) == 5
    assert result.p50_latency_ms < result.p95_latency_ms


@pytest.mark.parametrize(
    "readers,rejections,expected_p95", [(99, 94, 400), (100, 95, 0)]
)
def test_rate_limit_p95_includes_immediate_rejections(
    readers, rejections, expected_p95
):
    result = simulate(
        workload("rate-limit", concurrency=readers, backend_latency_ms=400)
    )

    assert result.cache_hits == 0
    assert result.cache_misses == readers
    assert len(events(result, "rate-limited")) == rejections
    assert result.backend_calls == result.peak_backend_concurrency == 5
    assert result.stampedes == 1
    assert result.p50_latency_ms == 0
    assert result.p95_latency_ms == expected_p95


def test_failed_lock_falls_back_to_visible_unprotected_load():
    result = simulate(workload("single-writer", concurrency=12, lock_failure=True))

    assert events(result, "lock-failed")
    assert not events(result, "lock-wait")
    assert result.backend_calls == result.peak_backend_concurrency == 12
    assert result.stampedes == 1
    assert "fail" in result.explanation.lower()


def test_repeated_request_has_identical_observation_and_ordered_events():
    request = workload("ttl-jitter", concurrency=37, hot_keys=5)
    first = simulate(request)
    second = simulate(request)

    assert first == second
    order = [(event.time_ms, event.request_id, event.event) for event in first.events]
    assert order == sorted(order)


@pytest.mark.parametrize(
    "field,value",
    [("hot_keys", 0), ("hot_keys", 6), ("concurrency", 0), ("concurrency", 101)],
)
def test_invalid_workload_rejected_before_simulation(field, value):
    with pytest.raises(ValidationError) as exc:
        workload("none", **{field: value})
    assert exc.value.errors()[0]["loc"] == (field,)
