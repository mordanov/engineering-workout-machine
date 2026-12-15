import pytest
from pydantic import ValidationError

from app.architecture_contracts import (
    ArchitectureChoice,
    ArchitectureObservation,
    ArchitectureRunRequest,
    DiagramNode,
    RequirementResult,
)


def test_valid_architecture_contract_models():
    choices = [
        ArchitectureChoice(concern="batch_ingestion", option="managed-batch"),
        ArchitectureChoice(concern="stream_ingestion", option="event-stream"),
    ]
    request = ArchitectureRunRequest(scenario_id="fresh-demand", choices=choices)
    requirement = RequirementResult(
        requirement="Fresh demand signals",
        status="satisfied",
        explanation="Streaming ingests demand changes promptly.",
    )
    node = DiagramNode(id="stream-ingestion", label="Event Stream", group="Ingestion")
    observation = ArchitectureObservation(
        nodes=[node],
        edges=[("stream-ingestion", "raw_storage")],
        scores={
            "cost": 60,
            "latency": 90,
            "reliability": 80,
            "governance": 70,
            "complexity": 50,
        },
        requirements=[requirement],
        tradeoffs=["Event streaming increases operational complexity."],
    )

    assert request.scenario_id == "fresh-demand"
    assert [choice.concern for choice in request.choices] == [
        "batch_ingestion",
        "stream_ingestion",
    ]
    assert observation.requirements[0].status == "satisfied"


def test_architecture_run_request_enforces_choice_bounds():
    choices = [
        ArchitectureChoice(concern="batch_ingestion", option="managed-batch")
    ]

    assert len(ArchitectureRunRequest(scenario_id="one", choices=choices).choices) == 1
    assert len(
        ArchitectureRunRequest(
            scenario_id="nine",
            choices=[
                ArchitectureChoice(concern=concern, option="option")
                for concern in (
                    "batch_ingestion",
                    "stream_ingestion",
                    "raw_storage",
                    "processing",
                    "analytical_serving",
                    "feature_serving",
                    "model_serving",
                    "governance",
                    "observability",
                )
            ],
        ).choices
    ) == 9

    with pytest.raises(ValidationError):
        ArchitectureRunRequest(scenario_id="empty", choices=[])

    with pytest.raises(ValidationError):
        ArchitectureRunRequest(
            scenario_id="ten",
            choices=[
                ArchitectureChoice(concern="batch_ingestion", option="option")
                for _ in range(10)
            ],
        )


def test_invalid_concern_and_requirement_status_are_rejected():
    with pytest.raises(ValidationError):
        ArchitectureChoice(concern="security", option="vault")  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        RequirementResult(
            requirement="Traceable datasets",
            status="unknown",
            explanation="No evidence.",
        )


def architecture_observation_scores():
    return {
        "cost": 60,
        "latency": 90,
        "reliability": 80,
        "governance": 70,
        "complexity": 50,
    }


def test_architecture_observation_score_schema_accepts_exact_five_keys():
    valid_scores = architecture_observation_scores()
    observation = ArchitectureObservation(
        nodes=[],
        edges=[],
        scores=valid_scores,
        requirements=[],
        tradeoffs=[],
    )

    assert observation.scores == valid_scores


@pytest.mark.parametrize(
    "missing_key",
    ["cost", "latency", "reliability", "governance", "complexity"],
)
def test_architecture_observation_score_schema_requires_every_key(missing_key):
    invalid_scores = architecture_observation_scores()
    del invalid_scores[missing_key]

    with pytest.raises(ValidationError):
        ArchitectureObservation(
            nodes=[],
            edges=[],
            scores=invalid_scores,
            requirements=[],
            tradeoffs=[],
        )


def test_architecture_observation_score_schema_rejects_extra_key():
    invalid_scores = {
        **architecture_observation_scores(),
        "security": 100,
    }

    with pytest.raises(ValidationError):
        ArchitectureObservation(
            nodes=[],
            edges=[],
            scores=invalid_scores,
            requirements=[],
            tradeoffs=[],
        )


@pytest.mark.parametrize("invalid_value", [True, "51", 51.0, 51.5])
def test_architecture_observation_score_schema_requires_strict_integers(
    invalid_value,
):
    invalid_scores = {
        **architecture_observation_scores(),
        "cost": invalid_value,
    }

    with pytest.raises(ValidationError):
        ArchitectureObservation(
            nodes=[],
            edges=[],
            scores=invalid_scores,
            requirements=[],
            tradeoffs=[],
        )
