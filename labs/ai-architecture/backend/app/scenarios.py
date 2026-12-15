from copy import deepcopy

from app.architecture_contracts import ArchitectureChoice, ArchitectureObservation
from app.scoring import score_architecture


_SCENARIOS: dict[str, dict[str, object]] = {
    "batch-mvp": {
        "id": "batch-mvp",
        "objective": "Establish the smallest architecture that moves daily sales data into an analytical workload.",
        "context": "The learner has regular batch extracts, a small training process, and dashboards that read sales history.",
        "required_concerns": [
            "batch_ingestion",
            "raw_storage",
            "processing",
            "analytical_serving",
        ],
        "prediction_question": "Which choices provide the required daily extracts, training runs, history, and dashboard queries?",
        "default_choices": [
            {"concern": "batch_ingestion", "option": "managed-batch"},
            {"concern": "raw_storage", "option": "lake"},
            {"concern": "processing", "option": "orchestrated-jobs"},
            {"concern": "analytical_serving", "option": "warehouse"},
        ],
        "counterexample": "Replace managed batch ingestion with scheduled scripts; the extracts remain possible, but retries are less visible.",
    },
    "fresh-demand": {
        "id": "fresh-demand",
        "objective": "Add intraday demand updates to an architecture that retains history and traces datasets.",
        "context": "Demand changes between daily extracts, and the team needs both current signals and traceable source data.",
        "required_concerns": [
            "batch_ingestion",
            "stream_ingestion",
            "raw_storage",
            "governance",
        ],
        "prediction_question": "Which ingestion and governance choices keep demand fresh while preserving lineage?",
        "default_choices": [
            {"concern": "batch_ingestion", "option": "managed-batch"},
            {"concern": "stream_ingestion", "option": "event-stream"},
            {"concern": "raw_storage", "option": "lake"},
            {"concern": "governance", "option": "catalog-lineage"},
        ],
        "counterexample": "Use micro-batching instead of a retained event stream; intraday updates arrive, but continuous delivery and replay are no longer fully represented.",
    },
    "lean-serving": {
        "id": "lean-serving",
        "objective": "Serve low-latency forecasts without introducing a separate feature store.",
        "context": "The model needs current features and predictions, but the team has limited capacity to operate another serving subsystem.",
        "required_concerns": [
            "feature_serving",
            "model_serving",
        ],
        "prediction_question": "Which feature and serving choices preserve low latency with fewer moving parts?",
        "default_choices": [
            {"concern": "feature_serving", "option": "embedded-features"},
            {"concern": "model_serving", "option": "realtime-api"},
        ],
        "counterexample": "Add an online feature store; feature reads become a separate subsystem, which changes synchronization and operational work.",
    },
    "governed": {
        "id": "governed",
        "objective": "Compare a governed baseline with local data definitions.",
        "context": "Daily extracts and historical inputs are needed, and the team is deciding how much lineage metadata to maintain.",
        "required_concerns": [
            "batch_ingestion",
            "raw_storage",
            "governance",
        ],
        "prediction_question": "How does cataloged lineage change the traceability result compared with local schemas?",
        "default_choices": [
            {"concern": "batch_ingestion", "option": "managed-batch"},
            {"concern": "raw_storage", "option": "lake"},
            {"concern": "governance", "option": "catalog-lineage"},
        ],
        "counterexample": "Replace catalog and lineage with local schemas; daily extracts and history remain, but dataset traceability is no longer explicit.",
    },
    "recovery": {
        "id": "recovery",
        "objective": "Design recovery behavior for batch failures and event backlog replay.",
        "context": "Failures can interrupt scheduled work, and retained events or repeatable jobs may help restore processing.",
        "required_concerns": [
            "batch_ingestion",
            "stream_ingestion",
            "raw_storage",
            "processing",
            "observability",
        ],
        "prediction_question": "Which choices combine repeatable processing, retained inputs, replay, and visible pipeline health?",
        "default_choices": [
            {"concern": "batch_ingestion", "option": "scheduled-scripts"},
            {"concern": "stream_ingestion", "option": "event-stream"},
            {"concern": "raw_storage", "option": "lake"},
            {"concern": "processing", "option": "orchestrated-jobs"},
            {"concern": "observability", "option": "job-logs"},
        ],
        "counterexample": "Swap scheduled scripts for managed batch; automatic retries become available, but the comparison may not include the same operational model.",
    },
    "cost-reduction": {
        "id": "cost-reduction",
        "objective": "Reduce idle serving costs while preserving BI, feature, and forecast outputs.",
        "context": "The learner is comparing usage-based analytics and scheduled predictions with more continuously provisioned alternatives.",
        "required_concerns": [
            "analytical_serving",
            "feature_serving",
            "model_serving",
        ],
        "prediction_question": "Which serving choices reduce idle capacity while keeping the required outputs available?",
        "default_choices": [
            {"concern": "analytical_serving", "option": "lake-query"},
            {"concern": "feature_serving", "option": "embedded-features"},
            {"concern": "model_serving", "option": "forecast-table"},
        ],
        "counterexample": "Choose a real-time API for on-demand predictions; latency can improve, but continuous serving capacity changes the cost profile.",
    },
}

for _scenario in _SCENARIOS.values():
    _scenario["choices"] = deepcopy(_scenario["default_choices"])


class UnknownScenario(ValueError):
    pass


def get_catalog() -> list[dict[str, object]]:
    return deepcopy(
        [
            scenario
            for scenario in _SCENARIOS.values()
        ]
    )


def score_scenario(
    scenario_id: str,
    choices: list[ArchitectureChoice],
) -> ArchitectureObservation:
    if scenario_id not in _SCENARIOS:
        raise UnknownScenario(f"Unknown scenario: {scenario_id}")
    return score_architecture(scenario_id, choices)
