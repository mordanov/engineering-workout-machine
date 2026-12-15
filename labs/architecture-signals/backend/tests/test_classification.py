import pytest
from pydantic import ValidationError

from app.classification import (
    classify_topic,
    compare_classification,
    reference_classification,
)


@pytest.mark.parametrize(
    ("title", "topic"),
    [
        ("From microservices to AI agents", "AI application architecture"),
        ("Data mesh and Kafka lakehouse", "Data platforms"),
        ("Distributed consistency and event queues", "Distributed systems"),
        ("Platform engineering on Kubernetes", "Platform engineering"),
        ("Team Topologies and Conway's law", "Sociotechnical architecture"),
        ("AI governance, security, and compliance policies", "Governance and decision practices"),
    ],
)
def test_explicit_topic_keyword_groups(title, topic):
    result = classify_topic(title)

    assert topic in result.topics
    assert 0.0 <= result.confidence <= 1.0
    assert result.confidence >= 0.7


def test_agentic_title_is_classified_as_ai_architecture():
    result = classify_topic("From microservices to AI agents")

    assert "AI application architecture" in result.topics
    assert "Distributed systems" in result.topics
    assert result.confidence >= 0.7


def test_docker_build_pipeline_is_only_platform_engineering():
    result = classify_topic("Build pipeline for Docker")

    assert result.topics == ["Platform engineering"]


def test_data_pipelines_is_classified_as_data_platforms():
    result = classify_topic("Data pipelines")

    assert result.topics == ["Data platforms"]


def test_walk_around_lake_falls_back_to_software_architecture():
    result = classify_topic("A walk around the lake")

    assert result.topics == ["Software architecture"]
    assert result.confidence < 0.5


def test_non_latin_title_is_valid_and_falls_back_for_topics():
    result = classify_topic("Архитектура распределённых систем")

    assert result.topics == ["Software architecture"]
    assert 0.0 <= result.confidence < 0.5


@pytest.mark.parametrize(
    "title",
    [None, "", "   ", 123, object(), ["microservices"]],
)
def test_malformed_or_unknown_titles_use_low_confidence_fallback(title):
    result = classify_topic(title)

    assert result.topics == ["Software architecture"]
    assert 0.0 <= result.confidence < 0.5


def test_unrelated_title_uses_low_confidence_software_architecture():
    result = classify_topic("A concise product launch update")

    assert result.topics == ["Software architecture"]
    assert 0.0 <= result.confidence < 0.5


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Saga and bulkhead patterns", "pattern"),
        ("Event-driven architecture", "pattern"),
        ("Monolith versus microservices", "tradeoff"),
        ("Saga vs choreography", "tradeoff"),
        ("The future of revolutionary AI", "hype"),
        ("A service architecture review", "tradeoff"),
    ],
)
def test_reference_classification_uses_transparent_curated_signals(title, expected):
    assert reference_classification(title) == expected


def test_reference_classification_accepts_a_reference_record():
    assert reference_classification({"title": "Saga pattern"}) == "pattern"


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Revolutionary saga pattern", "pattern"),
        ("The future of monolith versus microservices", "tradeoff"),
        ("The revolutionary future of architecture", "hype"),
    ],
)
def test_mixed_reference_signals_use_explicit_precedence(title, expected):
    assert reference_classification(title) == expected


def test_compare_classification_returns_reference_result_and_disclaimer():
    result = compare_classification(
        "dear-architects-315",
        "pattern",
        "Monolith versus microservices",
    )

    assert result.signal_id == "dear-architects-315"
    assert result.learner_classification == "pattern"
    assert result.reference_classification == "tradeoff"
    assert (
        "Educational reference, not the original author's classification."
        in result.explanation
    )


@pytest.mark.parametrize("classification", ["trend", "unknown", "", "Pattern", None])
def test_compare_classification_rejects_invalid_learner_values(classification):
    with pytest.raises(ValidationError):
        compare_classification("dear-architects-315", classification, "Saga pattern")


@pytest.mark.parametrize(
    ("signal_id", "title", "expected"),
    [
        ("dear-architects-hype", "Saga and bulkhead patterns", "pattern"),
        ("dear-architects-pattern", "Monolith versus microservices", "tradeoff"),
        ("dear-architects-tradeoff", "The future of revolutionary AI", "hype"),
    ],
)
def test_compare_classification_uses_title_text_not_signal_id(
    signal_id,
    title,
    expected,
):
    result = compare_classification(signal_id, expected, title)

    assert result.reference_classification == expected


def test_compare_classification_accepts_structured_title_object():
    result = compare_classification(
        "dear-architects-315",
        "tradeoff",
        {"title": "Monolith versus microservices"},
    )

    assert result.reference_classification == "tradeoff"


def test_compare_classification_accepts_non_latin_title():
    result = compare_classification(
        "dear-architects-japanese",
        "pattern",
        {"title": "分散システム"},
    )

    assert result.reference_classification == "tradeoff"


def test_compare_classification_rejects_missing_title_argument():
    with pytest.raises(TypeError):
        compare_classification("dear-architects-315", "pattern")


@pytest.mark.parametrize("title", [None, "", "   ", {}, {"name": "Missing title"}])
def test_compare_classification_rejects_missing_or_blank_title(title):
    with pytest.raises(ValueError, match="title"):
        compare_classification("dear-architects-315", "pattern", title)
