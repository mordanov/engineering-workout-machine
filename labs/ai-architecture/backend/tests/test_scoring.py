import pytest

from app.architecture_contracts import ArchitectureChoice, ArchitectureObservation
from app.scoring import score_architecture


def governed_choices(**overrides):
    options = {
        "batch_ingestion": "managed-batch",
        "stream_ingestion": "event-stream",
        "raw_storage": "lake",
        "governance": "catalog-lineage",
        "observability": "pipeline-slis",
        **overrides,
    }
    return [
        ArchitectureChoice(concern=concern, option=option)
        for concern, option in options.items()
    ]


def test_governed_streaming_platform_satisfies_freshness_and_lineage():
    result = score_architecture("fresh-governed", governed_choices())

    assert isinstance(result, ArchitectureObservation)
    requirements = {item.requirement: item for item in result.requirements}
    assert requirements["Fresh demand signals"].status == "satisfied"
    assert requirements["Traceable datasets"].status == "satisfied"
    assert "event-stream" in requirements["Fresh demand signals"].explanation
    assert "catalog-lineage" in requirements["Traceable datasets"].explanation
    assert result.scores["latency"] >= 70
    assert any("event-stream" in text and "latency" in text for text in result.tradeoffs)


def test_weaker_choices_explain_partial_and_violated_requirements():
    choices = governed_choices(stream_ingestion="micro-batch", governance="local-schemas")
    result = score_architecture("fresh-governed", choices)

    requirements = {item.requirement: item for item in result.requirements}
    assert requirements["Fresh demand signals"].status == "partial"
    assert "micro-batch" in requirements["Fresh demand signals"].explanation
    assert requirements["Traceable datasets"].status == "violated"
    assert "local-schemas" in requirements["Traceable datasets"].explanation
    assert result.scores["latency"] < 70
    assert result.scores["governance"] < 50


@pytest.mark.parametrize("option", ["lake", "unknown-option"])
def test_rejects_incompatible_or_unknown_stream_option(option):
    with pytest.raises(ValueError, match=option):
        score_architecture("fresh-governed", governed_choices(stream_ingestion=option))


def test_rejects_two_options_for_one_concern():
    choices = governed_choices()
    choices.append(ArchitectureChoice(concern="raw_storage", option="staging-tables"))
    with pytest.raises(ValueError, match="raw_storage"):
        score_architecture("fresh-governed", choices)


def test_rejects_each_missing_required_concern():
    choices = governed_choices()
    for missing in choices:
        with pytest.raises(ValueError, match=missing.concern):
            score_architecture("fresh-governed", [c for c in choices if c != missing])


def test_rejects_unknown_scenario_instead_of_skipping_requirements():
    with pytest.raises(ValueError, match="unknown-scenario"):
        score_architecture("unknown-scenario", governed_choices())


@pytest.mark.parametrize(
    "scenario, options, expected",
    [
        (
            "batch-mvp",
            {
                "batch_ingestion": "managed-batch",
                "raw_storage": "lake",
                "processing": "orchestrated-jobs",
                "analytical_serving": "warehouse",
            },
            {
                "Daily sales extracts": "satisfied",
                "Historical inputs": "satisfied",
                "Scheduled model training": "satisfied",
                "BI queries": "satisfied",
            },
        ),
        (
            "fresh-demand",
            {
                "batch_ingestion": "managed-batch",
                "stream_ingestion": "micro-batch",
                "raw_storage": "lake",
                "governance": "catalog-lineage",
            },
            {
                "Daily sales extracts": "satisfied",
                "Fresh demand signals": "partial",
                "Historical inputs": "satisfied",
                "Traceable datasets": "satisfied",
            },
        ),
        (
            "lean-serving",
            {"feature_serving": "embedded-features", "model_serving": "realtime-api"},
            {
                "Low-latency demand forecasts": "satisfied",
                "No separate feature store": "satisfied",
            },
        ),
        (
            "governed",
            {
                "batch_ingestion": "managed-batch",
                "raw_storage": "lake",
                "governance": "local-schemas",
            },
            {
                "Daily sales extracts": "satisfied",
                "Historical inputs": "satisfied",
                "Traceable datasets": "violated",
            },
        ),
        (
            "recovery",
            {
                "batch_ingestion": "scheduled-scripts",
                "stream_ingestion": "event-stream",
                "raw_storage": "lake",
                "processing": "orchestrated-jobs",
                "observability": "job-logs",
            },
            {
                "Recover failed batches": "partial",
                "Replay event backlog": "satisfied",
                "Pipeline health": "partial",
            },
        ),
        (
            "cost-reduction",
            {
                "analytical_serving": "lake-query",
                "feature_serving": "embedded-features",
                "model_serving": "forecast-table",
            },
            {
                "BI queries": "satisfied",
                "No separate feature store": "satisfied",
                "Reduce idle serving costs": "satisfied",
            },
        ),
    ],
)
def test_scenario_requirements_and_minimum_choices(scenario, options, expected):
    choices = [
        ArchitectureChoice(concern=concern, option=option)
        for concern, option in options.items()
    ]
    result = score_architecture(scenario, choices)

    assert {item.requirement: item.status for item in result.requirements} == expected
    for missing in choices:
        with pytest.raises(ValueError, match=missing.concern):
            score_architecture(scenario, [c for c in choices if c != missing])


@pytest.mark.parametrize(
    "analytics, serving, expected",
    [
        ("lake-query", "realtime-api", "partial"),
        ("warehouse", "forecast-table", "partial"),
        ("warehouse", "realtime-api", "violated"),
    ],
)
def test_cost_reduction_requires_savings_on_both_workloads(analytics, serving, expected):
    choices = [
        ArchitectureChoice(concern="analytical_serving", option=analytics),
        ArchitectureChoice(concern="feature_serving", option="embedded-features"),
        ArchitectureChoice(concern="model_serving", option=serving),
    ]
    result = score_architecture("cost-reduction", choices)

    requirements = {item.requirement: item.status for item in result.requirements}
    assert requirements["Reduce idle serving costs"] == expected


def test_same_selections_produce_the_same_observation_in_any_order():
    choices = governed_choices()
    result = score_architecture("fresh-governed", choices)
    assert score_architecture("fresh-governed", choices) == result
    assert score_architecture("fresh-governed", choices[::-1]) == result


def test_full_platform_scores_are_bounded_for_expensive_low_latency_choices():
    choices = governed_choices(
        processing="orchestrated-jobs",
        analytical_serving="warehouse",
        feature_serving="online-store",
        model_serving="realtime-api",
    )
    result = score_architecture("cost-reduction", choices)

    assert all(0 <= score <= 100 for score in result.scores.values())
    assert result.scores["cost"] == 0
    assert result.scores["latency"] == 100


@pytest.mark.parametrize("stream", ["event-stream", "micro-batch"])
def test_diagram_uses_only_selected_options_and_the_retailpulse_flow(stream):
    choices = governed_choices(stream_ingestion=stream)
    result = score_architecture("fresh-governed", choices)

    selected = {choice.option for choice in choices}
    assert len(result.nodes) == len(selected)
    assert {node.id for node in result.nodes} == selected
    assert ("managed-batch", "lake") in result.edges
    assert (stream, "lake") in result.edges
    assert all(source in selected and target in selected for source, target in result.edges)
