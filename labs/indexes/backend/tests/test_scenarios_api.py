import pytest
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_catalog_offers_guided_scenarios_and_runnable_options():
    response = client.get("/api/scenarios")
    assert response.status_code == 200
    catalog = {item["id"]: item for item in response.json()}
    assert set(catalog) == {
        "full-scan-vs-single",
        "composite-order",
        "range-stop",
        "covering-index",
        "like-function",
        "read-write-cost",
    }
    for item in catalog.values():
        assert item["title"] and item["objective"] and item["prediction"]
        assert item["options"] and item["counterexample"]

    scenario = catalog["covering-index"]
    columns = ["region", "status", "total_cents"]
    assert columns in scenario["options"]
    result = client.post(
        "/api/scenarios/covering-index/run",
        json={"scenario_id": scenario["id"], "index": {"columns": columns}, "samples": 2},
    )
    assert result.status_code == 200
    observation = result.json()
    assert "USING COVERING INDEX" in " ".join(observation["plan"])
    assert "local samples" in observation["explanation"]
    assert len(observation["sample_ms"]) == 2
    assert observation["rows_returned"] > 0


@pytest.mark.parametrize(
    "scenario_id, body, status",
    [
        ("missing", {"scenario_id": "missing"}, 404),
        ("range-stop", {"scenario_id": "composite-order"}, 422),
        ("range-stop", {"scenario_id": "range-stop", "index": {"columns": ["id"]}}, 422),
        ("range-stop", {"scenario_id": "range-stop", "rewrite_id": "direct"}, 422),
        ("range-stop", {"scenario_id": "range-stop", "samples": 11}, 422),
    ],
)
def test_run_rejects_unknown_scenarios_and_invalid_choices(scenario_id, body, status):
    response = client.post(f"/api/scenarios/{scenario_id}/run", json=body)
    assert response.status_code == status
    if status == 404:
        assert "Unknown scenario" in response.json()["detail"]
