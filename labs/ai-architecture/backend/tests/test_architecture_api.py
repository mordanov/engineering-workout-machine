import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.scoring import OPTION_EFFECTS
from app.scenarios import get_catalog


client = TestClient(app)

EXPECTED_SCENARIO_IDS = {
    "batch-mvp",
    "fresh-demand",
    "lean-serving",
    "governed",
    "recovery",
    "cost-reduction",
}


def test_catalog_contains_exactly_the_six_guided_scenarios_and_valid_defaults():
    response = client.get("/api/scenarios")

    assert response.status_code == 200
    raw_catalog = response.json()
    assert len(raw_catalog) == 6
    catalog = {item["id"]: item for item in raw_catalog}
    assert set(catalog) == EXPECTED_SCENARIO_IDS

    for scenario_id, item in catalog.items():
        assert item["objective"]
        assert item["context"]
        assert item["required_concerns"]
        assert item["prediction_question"]
        assert item["counterexample"]

        default_choices = item["default_choices"]
        assert default_choices
        assert item["choices"] == default_choices
        for choice in default_choices:
            effect = OPTION_EFFECTS[choice["option"]]
            assert effect.concern == choice["concern"]
        assert set(choice["concern"] for choice in default_choices) <= set(
            item["required_concerns"]
        )
        assert "http://" not in item["context"]
        assert "https://" not in item["context"]


def test_catalog_returns_deep_copies_with_independent_nested_choices():
    first = get_catalog()
    batch = next(item for item in first if item["id"] == "batch-mvp")
    batch["default_choices"][0]["option"] = "scheduled-scripts"

    assert batch["choices"][0]["option"] == "managed-batch"
    batch["choices"].clear()

    second = get_catalog()
    fresh_batch = next(item for item in second if item["id"] == "batch-mvp")
    assert len(fresh_batch["default_choices"]) == 4
    assert fresh_batch["choices"] == fresh_batch["default_choices"]


@pytest.mark.parametrize(
    "scenario_id",
    [
        "batch-mvp",
        "fresh-demand",
        "lean-serving",
        "governed",
        "recovery",
        "cost-reduction",
    ],
)
def test_each_catalog_scenario_can_be_run(scenario_id):
    catalog = client.get("/api/scenarios").json()
    scenario = next(item for item in catalog if item["id"] == scenario_id)

    response = client.post(
        f"/api/scenarios/{scenario_id}/run",
        json={
            "scenario_id": scenario_id,
            "choices": scenario["default_choices"],
        },
    )

    assert response.status_code == 200
    observation = response.json()
    assert set(observation["scores"]) == {
        "cost",
        "latency",
        "reliability",
        "governance",
        "complexity",
    }
    assert observation["nodes"]
    assert observation["requirements"]


def test_run_rejects_mismatched_scenario_ids():
    catalog = client.get("/api/scenarios").json()
    scenario = next(item for item in catalog if item["id"] == "batch-mvp")

    response = client.post(
        "/api/scenarios/batch-mvp/run",
        json={"scenario_id": "fresh-demand", "choices": scenario["default_choices"]},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Scenario IDs do not match"


def test_run_rejects_unknown_scenario():
    response = client.post(
        "/api/scenarios/missing/run",
        json={
            "scenario_id": "missing",
            "choices": [
                {"concern": "batch_ingestion", "option": "managed-batch"},
            ],
        },
    )

    assert response.status_code == 404
    assert "Unknown scenario" in response.json()["detail"]


def test_run_rejects_invalid_choice_option():
    response = client.post(
        "/api/scenarios/batch-mvp/run",
        json={
            "scenario_id": "batch-mvp",
            "choices": [
                {"concern": "batch_ingestion", "option": "unknown-option"},
            ],
        },
    )

    assert response.status_code == 422
    assert "unknown-option" in response.json()["detail"]


def test_run_rejects_missing_required_concerns():
    response = client.post(
        "/api/scenarios/batch-mvp/run",
        json={
            "scenario_id": "batch-mvp",
            "choices": [
                {"concern": "batch_ingestion", "option": "managed-batch"},
            ],
        },
    )

    assert response.status_code == 422
    assert "Missing required concerns" in response.json()["detail"]


def test_run_rejects_empty_choices_at_contract_validation():
    response = client.post(
        "/api/scenarios/batch-mvp/run",
        json={"scenario_id": "batch-mvp", "choices": []},
    )

    assert response.status_code == 422
