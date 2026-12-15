import pytest
from fastapi.testclient import TestClient

from app.cache_contracts import SimulationRequest
from app.main import app
from app.scenarios import get_scenarios
from app.simulator import simulate


client = TestClient(app)

EXPECTED_SCENARIO_IDS = {
    "expiry-stampede",
    "single-writer",
    "freshness-tradeoff",
    "expiry-jitter",
    "lock-failure",
    "penetration",
}


def test_catalog_contains_exactly_the_six_guided_scenarios():
    response = client.get("/api/scenarios")

    assert response.status_code == 200
    catalog = {item["id"]: item for item in response.json()}
    assert set(catalog) == EXPECTED_SCENARIO_IDS

    for item in catalog.values():
        assert item["objective"]
        assert item["recommended_strategy"]
        assert item["prediction_question"]
        assert item["default_request"]
        assert item["counterexample"]

        default_request = item["default_request"]
        validated = SimulationRequest.model_validate(default_request)
        assert default_request == validated.model_dump()
        SimulationRequest(
            scenario_id=item["id"],
            strategy=item["recommended_strategy"],
        )


def test_single_writer_default_uses_one_hot_key():
    catalog = client.get("/api/scenarios").json()
    scenario = next(item for item in catalog if item["id"] == "single-writer")

    assert scenario["default_request"]["hot_keys"] == 1


def test_penetration_metadata_uses_traffic_language_not_fake_behavior():
    catalog = client.get("/api/scenarios").json()
    scenario = next(item for item in catalog if item["id"] == "penetration")
    metadata = " ".join(
        [
            scenario["objective"],
            scenario["prediction_question"],
            scenario["counterexample"],
        ]
    ).lower()

    assert "cacheable" not in metadata
    assert "non-cacheable" not in metadata
    assert any(
        term in metadata
        for term in ("high-churn", "high-miss", "miss-heavy", "rate-limit")
    )


def test_catalog_returns_deep_copies_with_independent_default_requests():
    first = get_scenarios()
    first[0]["default_request"]["concurrency"] = 99

    second = get_scenarios()
    assert second[0]["default_request"]["concurrency"] != 99

    first_item = next(
        item for item in first if item["id"] == "freshness-tradeoff"
    )
    second_item = next(
        item for item in second if item["id"] == "freshness-tradeoff"
    )
    assert first_item["default_request"]["stale_allowed"] is True
    assert second_item["default_request"]["stale_allowed"] is True


@pytest.mark.parametrize("scenario_id", sorted(EXPECTED_SCENARIO_IDS))
def test_each_catalog_scenario_can_be_run_with_bounded_defaults(scenario_id):
    catalog = client.get("/api/scenarios").json()
    scenario = next(item for item in catalog if item["id"] == scenario_id)
    payload = dict(scenario["default_request"])

    response = client.post(
        f"/api/scenarios/{scenario_id}/run",
        json=payload,
    )

    assert response.status_code == 200
    assert response.json()["events"]
    assert response.json()["backend_calls"] >= 0


@pytest.mark.parametrize(
    ("scenario_id", "expected"),
    [
        (
            "expiry-stampede",
            {"strategy": "none", "backend_calls": 40, "cache_hits": 0, "stampedes": 1},
        ),
        (
            "single-writer",
            {"strategy": "single-writer", "backend_calls": 1, "cache_hits": 0, "stampedes": 0},
        ),
        (
            "freshness-tradeoff",
            {
                "strategy": "stale-while-revalidate",
                "backend_calls": 1,
                "cache_hits": 0,
                "stale_responses": 20,
                "stampedes": 0,
            },
        ),
        (
            "expiry-jitter",
            {"strategy": "ttl-jitter", "backend_calls": 12, "cache_hits": 32, "stampedes": 1},
        ),
        (
            "lock-failure",
            {"strategy": "single-writer", "backend_calls": 12, "cache_hits": 0, "stampedes": 1},
        ),
        (
            "penetration",
            {"strategy": "rate-limit", "backend_calls": 5, "cache_hits": 0, "stampedes": 2},
        ),
    ],
)
def test_scenario_defaults_have_scenario_specific_observations(
    scenario_id,
    expected,
):
    catalog = client.get("/api/scenarios").json()
    scenario = next(item for item in catalog if item["id"] == scenario_id)
    payload = dict(scenario["default_request"])

    response = client.post(
        f"/api/scenarios/{scenario_id}/run",
        json=payload,
    )

    assert response.status_code == 200
    observation = response.json()
    assert payload["strategy"] == expected["strategy"]
    assert observation["backend_calls"] == expected["backend_calls"]
    assert observation["cache_hits"] == expected["cache_hits"]
    assert observation["stampedes"] == expected["stampedes"]
    if "stale_responses" in expected:
        assert observation["stale_responses"] == expected["stale_responses"]


@pytest.mark.parametrize("scenario_id", sorted(EXPECTED_SCENARIO_IDS))
def test_run_response_equals_simulate_of_validated_default(scenario_id):
    catalog = client.get("/api/scenarios").json()
    scenario = next(item for item in catalog if item["id"] == scenario_id)
    payload = dict(scenario["default_request"])
    validated = SimulationRequest.model_validate(payload)

    response = client.post(
        f"/api/scenarios/{scenario_id}/run",
        json=payload,
    )

    assert response.status_code == 200
    assert response.json() == simulate(validated).model_dump(mode="json")


def test_run_rejects_mismatched_scenario_ids():
    response = client.post(
        "/api/scenarios/expiry-stampede/run",
        json={
            "scenario_id": "single-writer",
            "strategy": "single-writer",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Scenario IDs do not match"


def test_run_rejects_unknown_scenario():
    response = client.post(
        "/api/scenarios/missing/run",
        json={
            "scenario_id": "missing",
            "strategy": "none",
        },
    )

    assert response.status_code == 404
    assert "Unknown scenario" in response.json()["detail"]


@pytest.mark.parametrize(
    "payload",
    [
        {
            "scenario_id": "expiry-stampede",
            "strategy": "none",
            "concurrency": 0,
        },
        {
            "scenario_id": "expiry-stampede",
            "strategy": "none",
            "ttl_ms": 10_001,
        },
        {
            "scenario_id": "expiry-stampede",
            "strategy": "none",
            "hot_keys": 6,
        },
    ],
)
def test_run_preserves_pydantic_request_bounds(payload):
    response = client.post(
        f"/api/scenarios/{payload['scenario_id']}/run",
        json=payload,
    )

    assert response.status_code == 422


def test_same_request_has_same_timeline():
    payload = {
        "scenario_id": "expiry-stampede",
        "strategy": "none",
        "concurrency": 10,
    }
    first = client.post("/api/scenarios/expiry-stampede/run", json=payload)
    second = client.post("/api/scenarios/expiry-stampede/run", json=payload)

    assert first.status_code == 200
    assert first.json()["events"] == second.json()["events"]


def test_lock_failure_scenario_allows_lock_failure():
    catalog = client.get("/api/scenarios").json()
    scenario = next(item for item in catalog if item["id"] == "lock-failure")
    payload = dict(scenario["default_request"])
    assert payload["lock_failure"] is True

    response = client.post(
        "/api/scenarios/lock-failure/run",
        json=payload,
    )

    assert response.status_code == 200
    assert response.json()["explanation"]
    assert response.json()["backend_calls"] == 12
    assert response.json()["stampedes"] == 1
    event_names = [event["event"] for event in response.json()["events"]]
    assert "lock-failed" in event_names
    assert "lock-wait" not in event_names


def test_freshness_scenario_requires_a_stale_option():
    catalog = client.get("/api/scenarios").json()
    scenario = next(item for item in catalog if item["id"] == "freshness-tradeoff")
    payload = dict(scenario["default_request"])

    assert payload["stale_allowed"] is True
    assert scenario["recommended_strategy"] == "stale-while-revalidate"

    response = client.post(
        "/api/scenarios/freshness-tradeoff/run",
        json=payload,
    )

    assert response.status_code == 200


def test_other_scenario_defaults_use_normal_boolean_controls():
    catalog = client.get("/api/scenarios").json()
    normal_ids = EXPECTED_SCENARIO_IDS - {
        "freshness-tradeoff",
        "lock-failure",
    }

    for scenario_id in normal_ids:
        scenario = next(item for item in catalog if item["id"] == scenario_id)
        payload = scenario["default_request"]
        assert payload["lock_failure"] is False
        assert payload["stale_allowed"] is True
