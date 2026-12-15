import json
from pathlib import Path

import pytest

from app.signal_contracts import Signal
from app.source_adapter import parse_html_links, parse_html_links_with_warnings


SOURCE = "Learn Harness Engineering"
BASE = "https://walkinglabs.github.io/learn-harness-engineering/en/"
FETCHED = "2026-12-15T00:00:00Z"


def parse(html, *, source=SOURCE, fetched_at=FETCHED, **options):
    return parse_html_links(
        html,
        source=source,
        base_url=BASE,
        allowed_hosts={"walkinglabs.github.io", "docs.example.org"},
        fetched_at=fetched_at,
        **options,
    )


def test_parser_emits_only_allowed_plain_text_links():
    html = (Path(__file__).parent / "fixtures/harness-home.html").read_text()
    first, second = parse(html)

    assert str(first.url) == BASE + "lessons/context/"
    assert first.title == first.excerpt == "Agent context and verification"
    assert first.source == SOURCE
    assert first.fetched_at == FETCHED
    assert first.published_at is None
    assert {"context", "verification"} <= set(first.topics)
    assert str(second.url) == "https://walkinglabs.github.io/debug/"
    assert second.title == second.excerpt == "Debugging & observability"
    assert "observability" in second.topics
    assert first.id != second.id


def test_warning_count_distinguishes_malformed_items_from_filtered_links():
    html = """
        <a href="/one">One</a>
        <a href="https://[invalid">Broken</a>
        <a href="/no-title"> </a>
        <a href="/one#other">Duplicate</a>
        <a href="#local">Navigation</a>
        <a href="https://elsewhere.example/">External</a>
        <a href="mailto:editor@example.com">Email</a>
        <a href="/two">Two</a>
    """
    signals, warnings = parse_html_links_with_warnings(
        html, source=SOURCE, base_url=BASE, allowed_hosts={"walkinglabs.github.io"}, fetched_at=FETCHED,
    )
    assert warnings == 2
    assert signals == parse(html)
    assert [item.title for item in signals] == ["One", "Two"]


@pytest.mark.parametrize("href", [
    "http://walkinglabs.github.io/insecure",
    "ftp://walkinglabs.github.io/file",
    "javascript:void(0)",
    "mailto:editor@example.com",
    "//walkinglabs.github.io.evil.example/article",
    "https://notwalkinglabs.github.io/",
    "https://sub.walkinglabs.github.io/",
    "https://walkinglabs.github.io@outside.example/",
    "https://outside.example@walkinglabs.github.io/",
    "https:///missing-host",
    "///missing-host",
    "not a valid link",
    r"https:\\outside.example\guide",
    "#navigation",
    "/" + "x" * 2100,
])
def test_bad_links_are_skipped_without_losing_later_allowed_links(href):
    html = f'<a href="{href}">Skip me</a><a href="//docs.example.org/guide">Guide</a>'
    assert [str(item.url) for item in parse(html)] == ["https://docs.example.org/guide"]


def test_ids_are_stable_across_fetches_but_scoped_to_the_source():
    first, = parse('<a href="guide">Verification</a>')
    html = f'<a href="{BASE}guide">Updated title</a>'
    renamed, = parse(html, fetched_at="2026-12-16T00:00:00+00:00")
    other, = parse(html, source="Other course")

    assert len(bytes.fromhex(first.id)) == 32
    assert first.id == renamed.id != other.id
    assert renamed.topics
    assert 0 <= renamed.confidence < first.confidence <= 1


def test_fragments_share_a_canonical_url_and_identity_but_queries_are_distinct():
    first, other = parse("""
        <a href="guide#intro">Introduction</a>
        <a href="guide#summary">Summary</a>
        <a href="guide?version=2#intro">Revision</a>
    """)
    assert first.title == "Introduction"
    assert str(first.url) == BASE + "guide"
    assert first.id == parse('<a href="guide">Guide</a>')[0].id
    assert str(other.url) == BASE + "guide?version=2"


def test_configured_limit_only_counts_valid_distinct_items():
    config = json.loads((Path(__file__).parents[1] / "source_config.json").read_text())
    limit = config["max_items_per_source"]
    html = '<a href="http://outside.example.org/">Invalid</a><a href="0">First</a>'
    html += "".join(f'<a href="{n}">{n}</a>' for n in range(limit + 1))
    assert len(parse(html)) == limit
    assert [item.title for item in parse(html, max_items=2)] == ["First", "1"]
    assert parse(html, max_items=0) == []


def test_url_length_limit_applies_after_encoding_and_before_returning_signals():
    boundary = BASE + "x" * (2083 - len(BASE))
    html = f"""
        <a href="/{'ä' * 360}">Encoding exceeds limit</a>
        <a href="{boundary}x">One over limit</a>
        <a href="{boundary}#intro">Exactly at limit</a>
    """
    item, = parse(html)
    assert str(item.url) == boundary
    assert Signal.model_validate_json(item.model_dump_json()) == item


def test_text_limit_is_applied_after_whitespace_normalization():
    text = "abc " * 125 + "def"
    signal, = parse(f'<a href="intro">   {text}   </a>')
    assert signal.title == signal.excerpt == text[:500].rstrip()


@pytest.mark.parametrize("fetched_at", [None, "", "yesterday", "2026-12-15", "2026-02-30T12:30:00Z"])
def test_invalid_fetch_timestamp_is_not_treated_as_a_bad_link(fetched_at):
    with pytest.raises(ValueError, match="fetched_at"):
        parse('<a href="/one">One</a>', fetched_at=fetched_at)
