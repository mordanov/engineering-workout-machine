import json

import pytest
from pydantic import ValidationError

from app.cache_contracts import (
    CacheObservation,
    SimulationRequest,
    TimelineEvent,
)


def test_valid_simulation_request_defaults():
    request = SimulationRequest(
        scenario_id="expiry-stampede",
        strategy="none",
    )

    assert request.scenario_id == "expiry-stampede"
    assert request.strategy == "none"
    assert request.concurrency == 40
    assert request.ttl_ms == 1_000
    assert request.backend_latency_ms == 400
    assert request.hot_keys == 1
    assert request.stale_allowed is True
    assert request.lock_failure is False


@pytest.mark.parametrize(
    ("field_name", "invalid_value"),
    [
        ("concurrency", True),
        ("concurrency", False),
        ("ttl_ms", True),
        ("ttl_ms", False),
        ("backend_latency_ms", True),
        ("backend_latency_ms", False),
        ("hot_keys", True),
        ("hot_keys", False),
    ],
)
def test_simulation_request_rejects_bool_for_bounded_integers(
    field_name,
    invalid_value,
):
    values = {
        "scenario_id": "expiry-stampede",
        "strategy": "none",
        "concurrency": 40,
        "ttl_ms": 1_000,
        "backend_latency_ms": 400,
        "hot_keys": 1,
    }
    values[field_name] = invalid_value

    with pytest.raises(ValidationError):
        SimulationRequest(**values)


@pytest.mark.parametrize(
    ("field_name", "invalid_value"),
    [
        ("concurrency", "40"),
        ("concurrency", 40.0),
        ("ttl_ms", "1000"),
        ("ttl_ms", 1000.0),
        ("backend_latency_ms", "400"),
        ("backend_latency_ms", 400.0),
        ("hot_keys", "1"),
        ("hot_keys", 1.0),
    ],
)
def test_simulation_request_rejects_in_range_strings_and_floats_for_integers(
    field_name,
    invalid_value,
):
    values = {
        "scenario_id": "expiry-stampede",
        "strategy": "none",
        "concurrency": 40,
        "ttl_ms": 1_000,
        "backend_latency_ms": 400,
        "hot_keys": 1,
    }
    values[field_name] = invalid_value

    with pytest.raises(ValidationError):
        SimulationRequest(**values)


@pytest.mark.parametrize(
    ("field_name", "invalid_value"),
    [
        ("stale_allowed", 0),
        ("stale_allowed", 1),
        ("lock_failure", 0),
        ("lock_failure", 1),
    ],
)
def test_simulation_request_rejects_int_for_bool_fields(
    field_name,
    invalid_value,
):
    values = {
        "scenario_id": "expiry-stampede",
        "strategy": "none",
        "stale_allowed": True,
        "lock_failure": False,
    }
    values[field_name] = invalid_value

    with pytest.raises(ValidationError):
        SimulationRequest(**values)


@pytest.mark.parametrize(
    ("field_name", "invalid_value"),
    [
        ("concurrency", 0),
        ("concurrency", 101),
        ("ttl_ms", 99),
        ("ttl_ms", 10_001),
        ("backend_latency_ms", 9),
        ("backend_latency_ms", 5_001),
        ("hot_keys", 0),
        ("hot_keys", 6),
    ],
)
def test_simulation_request_rejects_out_of_bounds_integers(
    field_name,
    invalid_value,
):
    values = {
        "scenario_id": "expiry-stampede",
        "strategy": "none",
        "concurrency": 40,
        "ttl_ms": 1_000,
        "backend_latency_ms": 400,
        "hot_keys": 1,
    }
    values[field_name] = invalid_value

    with pytest.raises(ValidationError):
        SimulationRequest(**values)


def test_strategy_literal_accepts_exact_six_values():
    strategies = [
        "none",
        "single-writer",
        "stale-while-revalidate",
        "ttl-jitter",
        "proactive-refresh",
        "rate-limit",
    ]

    for strategy in strategies:
        request = SimulationRequest(
            scenario_id="expiry-stampede",
            strategy=strategy,
        )
        assert request.strategy == strategy


def test_strategy_literal_rejects_unknown_value():
    with pytest.raises(ValidationError):
        SimulationRequest(
            scenario_id="expiry-stampede",
            strategy="unknown",  # type: ignore[arg-type]
        )


def test_timeline_event_accepts_exact_event_literals():
    event_literals = [
        "request",
        "cache-hit",
        "cache-miss",
        "backend-start",
        "backend-complete",
        "cache-set",
        "stale-return",
        "lock-wait",
        "lock-failed",
        "rate-limited",
    ]

    for event in event_literals:
        timeline_event = TimelineEvent(
            time_ms=0,
            request_id=1,
            event=event,
            key="product:1",
        )
        assert timeline_event.event == event


def test_timeline_event_rejects_unknown_event():
    with pytest.raises(ValidationError):
        TimelineEvent(
            time_ms=0,
            request_id=1,
            event="unknown",  # type: ignore[arg-type]
            key="product:1",
        )


@pytest.mark.parametrize(
    ("field_name", "invalid_value"),
    [
        ("time_ms", True),
        ("time_ms", False),
        ("time_ms", "120"),
        ("time_ms", 120.0),
        ("request_id", True),
        ("request_id", False),
        ("request_id", "7"),
        ("request_id", 7.0),
    ],
)
def test_timeline_event_rejects_cross_types_for_integers(
    field_name,
    invalid_value,
):
    values = {
        "time_ms": 120,
        "request_id": 7,
        "event": "lock-wait",
        "key": "product:7",
    }
    values[field_name] = invalid_value

    with pytest.raises(ValidationError):
        TimelineEvent(**values)


@pytest.mark.parametrize(
    ("field_name", "invalid_value"),
    [
        ("cache_hits", True),
        ("cache_hits", "2"),
        ("cache_hits", 2.0),
        ("cache_misses", False),
        ("cache_misses", "3"),
        ("cache_misses", 3.0),
        ("stale_responses", True),
        ("stale_responses", "1"),
        ("stale_responses", 1.0),
        ("backend_calls", False),
        ("backend_calls", "1"),
        ("backend_calls", 1.0),
        ("peak_backend_concurrency", True),
        ("peak_backend_concurrency", "1"),
        ("peak_backend_concurrency", 1.0),
        ("p50_latency_ms", False),
        ("p50_latency_ms", "100"),
        ("p50_latency_ms", 100.0),
        ("p95_latency_ms", True),
        ("p95_latency_ms", "400"),
        ("p95_latency_ms", 400.0),
        ("stampedes", False),
        ("stampedes", "0"),
        ("stampedes", 0.0),
    ],
)
def test_cache_observation_rejects_cross_types_for_integers(
    field_name,
    invalid_value,
):
    values = {
        "events": [],
        "cache_hits": 2,
        "cache_misses": 3,
        "stale_responses": 1,
        "backend_calls": 1,
        "peak_backend_concurrency": 1,
        "p50_latency_ms": 100,
        "p95_latency_ms": 400,
        "stampedes": 0,
        "explanation": "One request owns the cache refresh.",
    }
    values[field_name] = invalid_value

    with pytest.raises(ValidationError):
        CacheObservation(**values)


def test_contract_models_enable_strict_mode():
    assert SimulationRequest.model_config["strict"] is True
    assert TimelineEvent.model_config["strict"] is True
    assert CacheObservation.model_config["strict"] is True


def test_valid_json_uses_native_booleans_and_integers():
    request = SimulationRequest.model_validate_json(
        '{"scenario_id":"expiry-stampede","strategy":"none",'
        '"concurrency":40,"ttl_ms":1000,"backend_latency_ms":400,'
        '"hot_keys":1,"stale_allowed":true,"lock_failure":false}'
    )
    event = TimelineEvent.model_validate_json(
        '{"time_ms":120,"request_id":7,"event":"lock-wait","key":"product:7"}'
    )
    observation = CacheObservation.model_validate_json(
        '{"events":[],"cache_hits":2,"cache_misses":3,"stale_responses":1,'
        '"backend_calls":1,"peak_backend_concurrency":1,"p50_latency_ms":100,'
        '"p95_latency_ms":400,"stampedes":0,"explanation":"strict JSON"}'
    )

    assert request.concurrency == 40
    assert request.stale_allowed is True
    assert request.lock_failure is False
    assert event.time_ms == 120
    assert event.request_id == 7
    assert observation.cache_hits == 2
    assert observation.p95_latency_ms == 400


def test_contracts_support_dict_and_json_serialization():
    request = SimulationRequest(
        scenario_id="expiry-stampede",
        strategy="single-writer",
    )
    event = TimelineEvent(
        time_ms=120,
        request_id=7,
        event="lock-wait",
        key="product:7",
    )
    observation = CacheObservation(
        events=[event],
        cache_hits=2,
        cache_misses=3,
        stale_responses=1,
        backend_calls=1,
        peak_backend_concurrency=1,
        p50_latency_ms=100,
        p95_latency_ms=400,
        stampedes=0,
        explanation="One request owns the cache refresh.",
    )

    assert request.model_dump()["hot_keys"] == 1
    assert event.model_dump() == {
        "time_ms": 120,
        "request_id": 7,
        "event": "lock-wait",
        "key": "product:7",
    }
    assert observation.model_dump()["events"] == [event.model_dump()]

    assert json.loads(request.model_dump_json())["strategy"] == "single-writer"
    assert json.loads(observation.model_dump_json())["stampedes"] == 0
