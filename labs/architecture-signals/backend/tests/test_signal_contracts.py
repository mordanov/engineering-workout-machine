import json
from pathlib import Path
from urllib.parse import urlparse

import pytest
from pydantic import ValidationError

from app.signal_contracts import (
    ArchitectureSignal,
    LearnerClassificationRequest,
    LearnerClassificationResult,
)


def valid_signal_payload():
    return {
        "id": "dear-architects-315",
        "issue_title": "Issue 315",
        "issue_url": "https://preview.mailerlite.io/preview/123/emails/315",
        "title": "From microservices to AI agents",
        "url": "https://deararchitects.xyz/p/from-microservices-to-ai-agents",
        "source": "Dear Architects",
        "published_at": "2026-12-10T12:00:00Z",
        "fetched_at": "2026-12-15T01:00:00Z",
        "topics": ["AI application architecture", "distributed systems"],
        "categorization_confidence": 0.9,
    }


def test_architecture_signal_accepts_valid_public_https_url():
    payload = valid_signal_payload()

    signal = ArchitectureSignal(**payload)

    assert str(signal.url) == payload["url"]
    assert str(signal.issue_url) == payload["issue_url"]
    assert set(ArchitectureSignal.model_fields) == {
        "id",
        "issue_title",
        "issue_url",
        "title",
        "url",
        "source",
        "published_at",
        "fetched_at",
        "topics",
        "categorization_confidence",
    }


@pytest.mark.parametrize("field", ["url", "issue_url"])
@pytest.mark.parametrize(
    "url",
    [
        "not-a-url",
        "deararchitects.xyz/archive",
        "ftp://deararchitects.xyz/archive",
        "javascript:alert(1)",
    ],
)
def test_architecture_signal_rejects_invalid_urls(field, url):
    payload = valid_signal_payload()
    payload[field] = url

    with pytest.raises(ValidationError):
        ArchitectureSignal(**payload)


@pytest.mark.parametrize("classification", ["pattern", "tradeoff", "hype"])
def test_learner_classification_literals_accept_documented_values(classification):
    request = LearnerClassificationRequest(
        signal_id="dear-architects-315",
        classification=classification,
    )
    result = LearnerClassificationResult(
        signal_id="dear-architects-315",
        learner_classification=classification,
        reference_classification=classification,
        explanation="Educational reference.",
    )

    assert request.classification == classification
    assert result.learner_classification == classification
    assert result.reference_classification == classification


@pytest.mark.parametrize("classification", ["trend", "unknown", "", "Pattern"])
def test_learner_classification_request_rejects_unknown_literal(classification):
    with pytest.raises(ValidationError):
        LearnerClassificationRequest(
            signal_id="dear-architects-315",
            classification=classification,
        )


@pytest.mark.parametrize("classification", ["trend", "unknown", "", "Pattern"])
def test_learner_classification_result_rejects_invalid_learner_classification(
    classification,
):
    with pytest.raises(ValidationError):
        LearnerClassificationResult(
            signal_id="dear-architects-315",
            learner_classification=classification,
            reference_classification="pattern",
            explanation="Educational reference.",
        )


@pytest.mark.parametrize("classification", ["trend", "unknown", "", "Pattern"])
def test_learner_classification_result_rejects_invalid_reference_classification(
    classification,
):
    with pytest.raises(ValidationError):
        LearnerClassificationResult(
            signal_id="dear-architects-315",
            learner_classification="pattern",
            reference_classification=classification,
            explanation="Educational reference.",
        )


@pytest.mark.parametrize(
    "field",
    [
        "id",
        "issue_title",
        "issue_url",
        "title",
        "url",
        "source",
        "published_at",
        "fetched_at",
        "topics",
        "categorization_confidence",
    ],
)
def test_architecture_signal_requires_all_fields(field):
    payload = valid_signal_payload()
    del payload[field]

    with pytest.raises(ValidationError):
        ArchitectureSignal(**payload)


@pytest.mark.parametrize(
    ("model", "payload"),
    [
        (
            LearnerClassificationRequest,
            {"classification": "pattern"},
        ),
        (
            LearnerClassificationRequest,
            {"signal_id": "dear-architects-315"},
        ),
        (
            LearnerClassificationResult,
            {
                "learner_classification": "pattern",
                "reference_classification": "tradeoff",
                "explanation": "Educational reference.",
            },
        ),
        (
            LearnerClassificationResult,
            {
                "signal_id": "dear-architects-315",
                "reference_classification": "tradeoff",
                "explanation": "Educational reference.",
            },
        ),
        (
            LearnerClassificationResult,
            {
                "signal_id": "dear-architects-315",
                "learner_classification": "pattern",
                "explanation": "Educational reference.",
            },
        ),
        (
            LearnerClassificationResult,
            {
                "signal_id": "dear-architects-315",
                "learner_classification": "pattern",
                "reference_classification": "tradeoff",
            },
        ),
    ],
)
def test_learner_classification_models_require_their_fields(model, payload):
    with pytest.raises(ValidationError):
        model(**payload)


def test_source_config_matches_dear_architects_archive_and_allowlist():
    config_path = Path(__file__).parents[1] / "source_config.json"
    config = json.loads(config_path.read_text())

    assert set(config) == {
        "primary_source",
        "allow_hosts",
        "connect_timeout_seconds",
        "read_timeout_seconds",
        "max_issues",
        "max_links_per_issue",
    }
    assert config["primary_source"] == {
        "id": "dear-architects",
        "name": "Dear Architects",
        "home_url": "https://deararchitects.xyz/",
        "archive_url": "https://deararchitects.xyz/archive",
        "kind": "archive",
    }
    assert config["allow_hosts"] == [
        "deararchitects.xyz",
        "www.deararchitects.xyz",
        "preview.mailerlite.io",
    ]
    assert urlparse(config["primary_source"]["archive_url"]).hostname in config["allow_hosts"]
    assert config["connect_timeout_seconds"] == 5
    assert config["read_timeout_seconds"] == 10
    assert config["max_issues"] == 20
    assert config["max_links_per_issue"] == 10
