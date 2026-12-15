import pytest
from pydantic import ValidationError

from app.index_contracts import IndexChoice, ScenarioRunRequest


def test_index_choice_accepts_one_to_three_columns():
    assert IndexChoice(columns=["region"]).columns == ["region"]
    assert IndexChoice(columns=["region", "status", "created_at"]).columns == [
        "region",
        "status",
        "created_at",
    ]


@pytest.mark.parametrize("columns", [[], ["region", "status", "created_at", "total_cents"]])
def test_index_choice_rejects_out_of_bounds_column_counts(columns):
    with pytest.raises(ValidationError):
        IndexChoice(columns=columns)


def test_scenario_request_defaults_to_five_samples():
    request = ScenarioRunRequest(scenario_id="composite-order")

    assert request.index is None
    assert request.rewrite_id is None
    assert request.samples == 5


@pytest.mark.parametrize("samples", [1, 10])
def test_scenario_request_accepts_samples_boundaries(samples):
    request = ScenarioRunRequest(scenario_id="composite-order", samples=samples)

    assert request.samples == samples


@pytest.mark.parametrize("samples", [0, 11])
def test_scenario_request_rejects_out_of_bounds_samples(samples):
    with pytest.raises(ValidationError):
        ScenarioRunRequest(scenario_id="composite-order", samples=samples)


@pytest.mark.parametrize("samples", [True, False, 1.0, "1"])
def test_scenario_request_does_not_coerce_samples_to_integers(samples):
    with pytest.raises(ValidationError):
        ScenarioRunRequest(scenario_id="composite-order", samples=samples)
