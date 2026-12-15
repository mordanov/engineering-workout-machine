from pathlib import Path

import pytest

from app.archive_adapter import parse_archive, parse_issue
from app.signal_contracts import ArchitectureSignal


FIXTURES = Path(__file__).parent / "fixtures"
HOME = "https://deararchitects.xyz/"
HOSTS = {"deararchitects.xyz", "preview.mailerlite.io"}
PREVIEW = "https://preview.mailerlite.io/preview/123/emails/315"
FETCHED = "2026-12-15T01:00:00Z"


@pytest.mark.parametrize(
    "page, expected",
    [
        ("home", [(PREVIEW, "Issue 315: Queues & limits")]),
        ("archive", [
            (PREVIEW, "Issue 315: Queues & limits"),
            (HOME + "archive/314", "Issue 314: Cache invalidation"),
            (HOME + "p/313", "Issue 313: Work queues"),
        ]),
    ],
)
def test_archive_keeps_unique_issue_previews_in_display_order(page, expected):
    html = (FIXTURES / f"dear-architects-{page}.html").read_text()
    url = HOME if page == "home" else HOME + "archive"
    for limit in (0, 2, 20):
        issues = parse_archive(html, archive_url=url, allowed_hosts=HOSTS, max_issues=limit)
        assert [(str(issue.url), issue.title) for issue in issues] == expected[:limit]


def test_archive_reads_visible_card_heading_without_title_attribute_or_surrounding_prose():
    html = (
        f'<a class="newsletter-card" href="{PREVIEW}">'
        '<div class="newsletter-body"><div class="newsletter-content">'
        '<h4>Issue 315: <em>Queues</em> &amp; limits</h4><p>Subscriber-only prose</p>'
        '</div></div></a>'
        '<a class="newsletter-card" href="https://deararchitects.xyz/p/hidden">'
        '<div class="newsletter-body" hidden><div class="newsletter-content">'
        '<h4>Hidden heading</h4></div></div></a>'
    )
    issues = parse_archive(html, HOME + "archive", HOSTS, 20)
    assert [issue.title for issue in issues] == ["Issue 315: Queues & limits"]
    assert parse_issue(html, "Issue 315", PREVIEW, max_links=10) == []


def test_issue_and_resource_titles_never_include_surrounding_prose():
    html = (
        '<a href="https://deararchitects.xyz/p/one"><h2>Title</h2><div>Subscriber prose</div></a>'
        '<a href="https://deararchitects.xyz/p/two" title=" Public   title ">'
        '<h1>Ignore this</h1><div>Subscriber prose</div></a>'
        '<a href="https://deararchitects.xyz/p/three"><strong>First</strong><h3>Second</h3></a>'
        '<a href="https://deararchitects.xyz/p/four"><div>Subscriber prose</div></a>'
        '<a href="https://deararchitects.xyz/p/five"><h2><div>Subscriber prose</div></h2></a>'
        '<a href="https://deararchitects.xyz/p/six"><p>Subscriber prose</p></a>'
    )
    issues = parse_archive(html, HOME, HOSTS, 10)
    resources = parse_issue(html, "Issue 315", PREVIEW, max_links=10)
    assert [issue.title for issue in issues] == ["Title", "Public title", "First"]
    assert [item.title for item in resources] == ["Title", "Public title", "First"]


def test_plain_resource_links_use_only_direct_text_nodes():
    html = (
        '<a href="https://example.com">Useful public resource</a>'
        '<a href="https://example.org">Another <div>Subscriber prose</div> resource'
        '<p>Subscriber prose</p><!-- private comment --></a>'
    )
    resources = parse_issue(html, "Issue 315", PREVIEW, max_links=10)
    assert [(item.url.host, item.title) for item in resources] == [
        ("example.com", "Useful public resource"), ("example.org", "Another resource"),
    ]


def test_nested_strong_in_paragraph_is_not_a_resource_title():
    html = (
        '<a href="https://example.com">Useful public resource'
        '<p><strong>Subscriber-only prose.</strong></p></a>'
    )
    items = parse_issue(html, "Issue 315", PREVIEW, max_links=10)
    assert [item.title for item in items] == ["Useful public resource"]
    assert "Subscriber-only prose." not in items[0].model_dump_json()


def test_only_visible_inline_text_contributes_to_link_titles():
    html = (
        '<a href="https://deararchitects.xyz/p/one">'
        '<h2 hidden>Hidden heading</h2><h3 aria-hidden="true">Subscriber prose</h3>'
        'Useful <span><em>public</em> <i>resource</i></span>'
        '<section>Subscriber prose</section><b style="DISPLAY: none">Hidden</b></a>'
        '<a href="https://deararchitects.xyz/p/two">'
        '<h4>Better <b>queues</b><section>Subscriber prose</section>'
        '<span style="visibility: hidden;">Secret</span></h4></a>'
        '<a href="https://deararchitects.xyz/p/three" hidden title="Hidden">Ignored</a>'
        '<div aria-hidden="true"><a href="https://deararchitects.xyz/p/four">Ignored</a></div>'
        '<a href="https://deararchitects.xyz/p/five"><section>Subscriber prose</section></a>'
    )
    expected = ["Useful public resource", "Better queues"]
    assert [item.title for item in parse_archive(html, HOME, HOSTS, 10)] == expected
    assert [item.title for item in parse_issue(html, "Issue 315", PREVIEW, max_links=10)] == expected


def test_nested_anchors_are_skipped_without_losing_the_next_resource():
    html = (
        '<a href="https://deararchitects.xyz/p/outer"><h2>Outer<div>'
        '<a href="https://deararchitects.xyz/p/nested">Nested</a>'
        '</div></h2></a>'
        '<a href="https://deararchitects.xyz/p/valid">Visible <em>resource</em></a>'
    )
    assert [item.title for item in parse_archive(html, HOME, HOSTS, 10)] == ["Visible resource"]
    assert [item.title for item in parse_issue(html, "Issue 315", PREVIEW, max_links=10)] == ["Visible resource"]


@pytest.mark.parametrize("leading", [
    '<article hidden>{link}</article>',
    '<article aria-hidden="true">{link}</article>',
    '<article style="display: none">{link}</article>',
    '<div style="visibility: hidden"><article>{link}</article></div>',
    '<template><article>{link}</article></template>',
    '<noscript><article>{link}</article></noscript>',
])
def test_issue_uses_the_first_visible_article(leading):
    html = (
        leading.format(link='<a href="https://example.org/hidden">Hidden</a>')
        + '<a href="https://example.org/outside">Outside</a>'
        '<article><a href="https://example.org/visible">Visible</a></article>'
        '<article><a href="https://example.org/next">Later article</a></article>'
    )
    assert [item.title for item in parse_issue(html, "Issue 315", PREVIEW, max_links=10)] == ["Visible"]


def test_no_visible_article_falls_back_to_bounded_visible_document_links():
    html = (
        '<article hidden><a href="https://example.org/hidden">Hidden</a></article>'
        '<noscript><a href="https://example.org/disabled">Disabled</a></noscript>'
        '<template><a href="https://example.org/template">Template</a></template>'
        '<a href="https://example.org/first">First</a>'
        '<a href="https://example.org/second">Second</a>'
    )
    assert [item.title for item in parse_issue(html, "Issue 315", PREVIEW, max_links=1)] == ["First"]


@pytest.mark.parametrize("level", ["h4", "h5", "h6"])
def test_direct_card_heading_takes_priority_over_plain_text(level):
    html = (
        f'<a href="{PREVIEW}">Preview <div><{level}>Subscriber prose</{level}></div>'
        f'<{level}>Issue 315</{level}><p>Subscriber prose</p></a>'
    )
    assert [item.title for item in parse_archive(html, HOME, HOSTS, 1)] == ["Issue 315"]
    assert [item.title for item in parse_issue(html, "Issue 315", PREVIEW, max_links=1)] == ["Issue 315"]


@pytest.mark.parametrize("base", ["http://deararchitects.xyz/", "https://other.example/", "https://["])
def test_unapproved_base_never_yields_fetch_targets(base):
    assert not parse_archive(f'<a href="{PREVIEW}"><h2>Issue</h2></a>', base, HOSTS, 1)


def test_malformed_or_unapproved_previews_do_not_use_the_issue_budget():
    prefix = HOME + "p/"
    longest = prefix + "a" * (2083 - len(prefix))
    rejected = [
        "http://deararchitects.xyz/p/1",
        "https://deararchitects.xyz.example/p/1",
        "//preview.mailerlite.io/preview/1",
        "https://user@deararchitects.xyz/p/1",
        "https://deararchitects.xyz:bad/p/1",
        "https://[",
        "javascript:alert(1)",
        "/p/bad path",
        longest + "b",
        prefix + "é" * 500,
    ]
    html = "".join(f'<a href="{href}"><h2>Malformed</h2></a>' for href in rejected)
    html += f'<a href="/p/1"> </a><a href="{longest}"><h2>Valid</h2></a>'
    issues = parse_archive(html, HOME, {"deararchitects.xyz"}, 1)
    assert [str(issue.url) for issue in issues] == [longest]


def test_preview_retains_only_linked_titles_and_original_https_metadata():
    html = (FIXTURES / "dear-architects-issue.html").read_text()
    items = parse_issue(html, " Issue  315 ", PREVIEW + "#first", max_links=2, fetched_at=FETCHED)
    assert [(item.title, str(item.url)) for item in items] == [
        ("Bounded queues & limits", "https://example.org/queues"),
        ("Cache budgets", "https://journal.example/cache?q=1&lang=en"),
    ]
    for item in items:
        assert item.issue_title == "Issue 315"
        assert str(item.issue_url) == PREVIEW
        assert item.source == "Dear Architects"
        assert item.fetched_at == FETCHED
        assert item.published_at is None
        assert item.topics == []
        assert item.categorization_confidence == 0.0
        serialized = item.model_dump_json()
        assert "Subscriber-only" not in serialized
        assert ArchitectureSignal.model_validate_json(serialized) == item
    again = parse_issue(html, "Renamed issue", PREVIEW, max_links=2)
    assert [item.id for item in items] == [item.id for item in again]
    assert len({item.id for item in items}) == 2


def test_issue_parser_does_not_persist_newsletter_body_or_navigation():
    html = (
        '<nav><a href="https://example.com/home" title="Home">Home</a></nav>'
        '<article><p>subscriber prose</p>'
        '<a href="https://example.com/body"><p>subscriber prose</p></a>'
        f'<a href="https://example.com/long"><strong>{"subscriber prose " * 50}</strong></a>'
        '<a href="https://example.com"><strong>Useful public resource</strong></a></article>'
        '<footer><a href="https://example.com/out" title="Unsubscribe">Unsubscribe</a></footer>'
    )
    parsed = parse_issue(html, "Issue 315", PREVIEW, max_links=10)
    assert [(item.url.host, item.title) for item in parsed] == [
        ("example.com", "Useful public resource")
    ]
    assert "subscriber prose" not in parsed[0].model_dump_json()


def test_preview_missing_resource_headings_is_not_mistaken_for_a_valid_issue():
    html = (
        '<table><tr><td><a href="https://deararchitects.xyz/archive">Archive</a></td></tr>'
        '<tr><td><a href="https://example.org/preferences">Unsubscribe</a></td></tr></table>'
    )
    assert parse_issue(html, "Incomplete", PREVIEW, max_links=10) == []


def test_issue_skips_unsafe_and_unusable_links_before_limiting():
    invalid = [
        "https://[", "http://example.org", "https:///missing-host", "https://u:p@example.org",
        "mailto:hello@example.org", "javascript:void(0)", "/relative", "//example.org",
        "https://example.org/" + "a" * 2083,
        "https://example.org/" + "é" * 500,
    ]
    html = "".join(f'<a href="{href}"><strong>Invalid</strong></a>' for href in invalid)
    html += '<a href="https://example.org/empty"><img alt="logo"></a>'
    html += '<a href="https://example.org/first" title="First"></a>'
    html += '<a href="https://example.org/next" title="Next"></a>'
    assert parse_issue(html, None, PREVIEW, max_links=0) == []
    items = parse_issue(html, None, PREVIEW, max_links=1)
    assert [str(item.url) for item in items] == ["https://example.org/first"]
