from copy import deepcopy

from app.cache_contracts import SimulationRequest, Strategy


def _default_request(
    *,
    scenario_id: str,
    strategy: Strategy,
    concurrency: int = 40,
    ttl_ms: int = 1_000,
    backend_latency_ms: int = 400,
    hot_keys: int = 1,
    stale_allowed: bool = True,
    lock_failure: bool = False,
) -> dict[str, object]:
    return SimulationRequest(
        scenario_id=scenario_id,
        strategy=strategy,
        concurrency=concurrency,
        ttl_ms=ttl_ms,
        backend_latency_ms=backend_latency_ms,
        hot_keys=hot_keys,
        stale_allowed=stale_allowed,
        lock_failure=lock_failure,
    ).model_dump()


_SCENARIOS: dict[str, dict[str, object]] = {
    "expiry-stampede": {
        "id": "expiry-stampede",
        "objective": (
            "Compare cache protection when many readers encounter the same "
            "expired key."
        ),
        "recommended_strategy": "single-writer",
        "prediction_question": (
            "How many backend calls remain when one reader owns the refresh?"
        ),
        "default_request": _default_request(
            scenario_id="expiry-stampede",
            strategy="none",
        ),
        "counterexample": (
            "Choose no protection and all synchronized readers will refresh "
            "the key independently."
        ),
    },
    "single-writer": {
        "id": "single-writer",
        "objective": (
            "Measure how one writer per hot key bounds duplicate backend work."
        ),
        "recommended_strategy": "single-writer",
        "prediction_question": (
            "How does backend load change as the number of hot keys grows?"
        ),
        "default_request": _default_request(
            scenario_id="single-writer",
            strategy="single-writer",
        ),
        "counterexample": (
            "Remove the writer protection and each reader will issue a "
            "backend call at expiry."
        ),
    },
    "freshness-tradeoff": {
        "id": "freshness-tradeoff",
        "objective": (
            "Serve stale data quickly while one writer refreshes the cache."
        ),
        "recommended_strategy": "stale-while-revalidate",
        "prediction_question": (
            "How much of the response latency stays low when stale data is allowed?"
        ),
        "default_request": _default_request(
            scenario_id="freshness-tradeoff",
            strategy="stale-while-revalidate",
            concurrency=20,
            backend_latency_ms=800,
        ),
        "counterexample": (
            "Disallow stale reads and the waiting readers inherit the full "
            "backend latency."
        ),
    },
    "expiry-jitter": {
        "id": "expiry-jitter",
        "objective": (
            "Spread key expirations so synchronized misses occur less often."
        ),
        "recommended_strategy": "ttl-jitter",
        "prediction_question": (
            "Which expirations remain fresh at the original request time?"
        ),
        "default_request": _default_request(
            scenario_id="expiry-jitter",
            strategy="ttl-jitter",
            hot_keys=5,
        ),
        "counterexample": (
            "Remove jitter and every key expires together, recreating the "
            "synchronized backend burst."
        ),
    },
    "lock-failure": {
        "id": "lock-failure",
        "objective": (
            "Observe the backend load when a lock fails open during expiry."
        ),
        "recommended_strategy": "single-writer",
        "prediction_question": (
            "How visible is the failed lock in backend concurrency and latency?"
        ),
        "default_request": _default_request(
            scenario_id="lock-failure",
            strategy="single-writer",
            concurrency=12,
            lock_failure=True,
        ),
        "counterexample": (
            "Set lock failure to false and the readers wait for one writer "
            "instead of each fetching independently."
        ),
    },
    "penetration": {
        "id": "penetration",
        "objective": (
            "Protect backend capacity from a high-churn, miss-heavy workload."
        ),
        "recommended_strategy": "rate-limit",
        "prediction_question": (
            "How many rate-limited misses can reach the backend in the configured window?"
        ),
        "default_request": _default_request(
            scenario_id="penetration",
            strategy="rate-limit",
            concurrency=80,
            hot_keys=3,
        ),
        "counterexample": (
            "Remove the rate limit and every miss reaches the backend, "
            "even when the traffic is miss-heavy."
        ),
    },
}


class UnknownScenario(ValueError):
    pass


def get_scenarios() -> list[dict[str, object]]:
    return deepcopy(
        [scenario for scenario in _SCENARIOS.values()]
    )


def get_scenario(scenario_id: str) -> dict[str, object]:
    if scenario_id not in _SCENARIOS:
        raise UnknownScenario(f"Unknown scenario: {scenario_id}")
    return deepcopy(_SCENARIOS[scenario_id])


get_catalog = get_scenarios


for _scenario in _SCENARIOS.values():
    _request = _scenario["default_request"]
    if isinstance(_request, dict):
        SimulationRequest.model_validate(_request)
