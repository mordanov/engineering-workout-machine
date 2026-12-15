import json
from pathlib import Path
from urllib.parse import urlparse

import pytest
from pydantic import ValidationError

from app.signal_contracts import RefreshResult, Signal, SourceStatus


def valid_signal_payload():
    return {
        "id": "signal-1",
        "title": "Test signal",
        "url": "https://walkinglabs.github.io/learn-harness-engineering/en/lesson/",
        "source": "Learn Harness Engineering",
        "published_at": "2026-12-15T00:00:00Z",
        "fetched_at": "2026-12-15T01:00:00Z",
        "excerpt": "A normalized signal excerpt.",
        "topics": ["harness", "agents"],
        "confidence": 0.9,
    }


def test_signal_accepts_http_urls_and_keeps_timestamps_as_strings():
    payload = valid_signal_payload()

    signal = Signal(**payload)

    assert str(signal.url) == payload["url"]
    assert signal.published_at == "2026-12-15T00:00:00Z"
    assert signal.fetched_at == "2026-12-15T01:00:00Z"


@pytest.mark.parametrize(
    "url",
    [
        "not-a-url",
        "walkinglabs.github.io/learn-harness-engineering/",
        "ftp://walkinglabs.github.io/learn-harness-engineering/",
    ],
)
def test_signal_rejects_invalid_urls(url):
    payload = valid_signal_payload()
    payload["url"] = url

    with pytest.raises(ValidationError):
        Signal(**payload)


@pytest.mark.parametrize("state", ["fresh", "stale", "unavailable"])
def test_source_status_accepts_documented_states(state):
    status = SourceStatus(
        source="Learn Harness Engineering",
        state=state,
        fetched_at="2026-12-15T01:00:00Z",
    )

    assert status.state == state
    assert status.error is None
    assert status.warning_count == 0


def test_source_status_rejects_negative_warning_count():
    with pytest.raises(ValidationError, match="warning_count"):
        SourceStatus(source="harness", state="fresh", fetched_at=None, warning_count=-1)


def test_source_status_rejects_unknown_state():
    with pytest.raises(ValidationError):
        SourceStatus(
            source="Learn Harness Engineering",
            state="unknown",
            fetched_at=None,
        )


def test_refresh_result_normalizes_strict_model_lists():
    payload = valid_signal_payload()
    result = RefreshResult(
        signals=[payload],
        sources=[
            {
                "source": "Learn Harness Engineering",
                "state": "fresh",
                "fetched_at": "2026-12-15T01:00:00Z",
            }
        ],
    )

    assert isinstance(result.signals, list)
    assert isinstance(result.signals[0], Signal)
    assert isinstance(result.sources, list)
    assert isinstance(result.sources[0], SourceStatus)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("signals", ["not-a-signal"]),
        ("sources", ["not-a-source-status"]),
    ],
)
def test_refresh_result_rejects_non_model_list_items(field, value):
    values = {"signals": [], "sources": []}
    values[field] = value

    with pytest.raises(ValidationError):
        RefreshResult(**values)


def test_refresh_result_accepts_tuple_list_inputs():
    result = RefreshResult(
        signals=(valid_signal_payload(),),
        sources=(
            {
                "source": "Learn Harness Engineering",
                "state": "fresh",
                "fetched_at": "2026-12-15T01:00:00Z",
            },
        ),
    )

    assert isinstance(result.signals, list)
    assert isinstance(result.signals[0], Signal)
    assert isinstance(result.sources, list)
    assert isinstance(result.sources[0], SourceStatus)


def test_source_config_matches_primary_source_allowlist_and_limits():
    config_path = Path(__file__).parents[1] / "source_config.json"
    config = json.loads(config_path.read_text())

    assert set(config) == {
        "sources",
        "allow_hosts",
        "connect_timeout_seconds",
        "read_timeout_seconds",
        "max_items_per_source",
    }
    assert config["sources"] == [
        {
            "id": "learn-harness-engineering",
            "name": "Learn Harness Engineering",
            "url": "https://walkinglabs.github.io/learn-harness-engineering/en/",
            "kind": "html-links",
        }
    ]
    assert config["allow_hosts"] == ["walkinglabs.github.io"]
    assert urlparse(config["sources"][0]["url"]).hostname in config["allow_hosts"]
    assert config["connect_timeout_seconds"] == 5
    assert config["read_timeout_seconds"] == 10
    assert config["max_items_per_source"] == 30
