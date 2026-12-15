import json
from functools import partial
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main, refresh
from app.classification import REFERENCE_DISCLAIMER
from app.store import SignalStore


FIXTURES = Path(__file__).parent / "fixtures"
ARCHIVE = "https://deararchitects.xyz/archive"
PREVIEW = "https://preview.mailerlite.io/preview/123/emails/315"
ARCHIVE_HTML = (FIXTURES / "dear-architects-archive.html").read_text()
ISSUE_HTML = (FIXTURES / "dear-architects-issue.html").read_text()


@pytest.fixture
def store(tmp_path):
    return SignalStore(tmp_path / "signals.db")


@pytest.fixture
def api(store, monkeypatch):
    monkeypatch.setattr(main, "store", store)
    with TestClient(main.app) as client:
        yield client


def html(body):
    return httpx.Response(200, text=body, headers={"Content-Type": "text/html; charset=UTF-8"})


def run_refresh(store, handler):
    with httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True) as client:
        return refresh.refresh_archive(store, client=client)


class TrackedStream(httpx.SyncByteStream):
    def __init__(self, chunks):
        self.chunks = chunks
        self.closed = False
        self.started = False

    def __iter__(self):
        self.started = True
        yield from self.chunks

    def close(self):
        self.closed = True


@pytest.mark.parametrize("slow_url", [ARCHIVE, PREVIEW])
def test_stream_closes_at_deadline_without_using_partial_html(store, monkeypatch, slow_url):
    elapsed = 0
    monkeypatch.setattr(refresh, "monotonic", lambda: elapsed)
    requests = []

    def chunks():
        nonlocal elapsed
        for delay in (8, 8, 8.5, 0.6):
            assert requests[-1].extensions["timeout"]["read"] == min(1, 25 - elapsed)
            elapsed += delay
            yield (ARCHIVE_HTML if slow_url == ARCHIVE else ISSUE_HTML).encode()
        pytest.fail("body read after deadline")

    stream = TrackedStream(chunks())

    def respond(request):
        requests.append(request)
        if str(request.url) == slow_url:
            return httpx.Response(200, headers={"content-type": "text/html"}, stream=stream)
        return html(ARCHIVE_HTML)

    result = run_refresh(store, respond)
    assert stream.closed
    assert elapsed == pytest.approx(25.1)
    assert [str(r.url) for r in requests] == ([ARCHIVE] if slow_url == ARCHIVE else [ARCHIVE, PREVIEW])
    assert result.status.state == "unavailable"
    assert not result.signals
    if slow_url == ARCHIVE:
        assert "deadline" in result.status.error
    else:
        assert result.status.warning_count == 3


@pytest.mark.parametrize(("status", "headers"), [
    (302, {"content-type": "text/html"}),
    (503, {"content-type": "text/html"}),
    (200, {"content-type": "text/plain"}),
    (200, {"content-type": "text/html", "content-length": "3000000"}),
])
def test_rejected_responses_are_closed_without_reading_the_body(store, status, headers):
    streams = []

    def respond(request):
        stream = TrackedStream([b"rejected body"])
        streams.append(stream)
        return httpx.Response(status, headers=headers, stream=stream)

    result = run_refresh(store, respond)
    assert len(streams) == (2 if status == 503 else 1)
    assert all(stream.closed and not stream.started for stream in streams)
    assert result.status.state == "unavailable"


def test_stream_stops_at_decoded_body_limit_without_content_length(store):
    def chunks():
        yield b" " * (2 * 1024 * 1024)
        yield b"x"
        pytest.fail("oversized stream was not stopped")

    stream = TrackedStream(chunks())
    result = run_refresh(store, lambda r: httpx.Response(
        200, headers={"content-type": "text/html"}, stream=stream,
    ))
    assert stream.closed
    assert result.status.state == "unavailable"
    assert "too large" in result.status.error


def test_partial_refresh_skips_redirect_and_never_requests_original_links(store):
    requests = []

    def respond(request):
        url = str(request.url)
        requests.append(url)
        if url == ARCHIVE:
            return html(ARCHIVE_HTML + '<a href="https://deararchitects.xyz.fake/p/1">Bad</a>')
        if url == PREVIEW:
            return html(ISSUE_HTML)
        if url == ARCHIVE + "/314":
            return httpx.Response(302, headers={"Location": "https://example.org/private"})
        if request.url.path == "/p/313":
            return html('<a href="https://example.org/ai">From microservices to AI agents</a>')
        pytest.fail(f"Unexpected outbound request: {url}")

    result = run_refresh(store, respond)
    assert requests == [ARCHIVE, PREVIEW, ARCHIVE + "/314", "https://deararchitects.xyz/p/313"]
    assert result.status.state == "fresh"
    assert result.status.warning_count == 1
    assert len(result.signals) == 4
    assert str(result.signals[0].issue_url) == PREVIEW
    assert str(result.signals[-1].issue_url) == "https://deararchitects.xyz/p/313"
    assert result.signals[-1].issue_title == "Issue 313: Work queues"
    assert "AI application architecture" in result.signals[-1].topics
    assert result.signals[-1].categorization_confidence >= 0.7
    assert all(s.topics and s.fetched_at == result.status.fetched_at for s in result.signals)
    assert "Subscriber-only" not in result.model_dump_json()
    assert b"Subscriber-only" not in store.path.read_bytes()


@pytest.mark.parametrize(
    ("archive_delay", "preview_delay", "expected_timeouts"),
    [(9, 14.5, [1, 0.5]), (9, 15.5, [0.5])],
)
def test_deadline_bounds_preview_attempts_and_counts_skipped_issues(
    store, monkeypatch, archive_delay, preview_delay, expected_timeouts,
):
    elapsed = 0
    monkeypatch.setattr(refresh, "monotonic", lambda: elapsed)
    attempts = []

    def respond(request):
        nonlocal elapsed
        assert elapsed < 25, "request scheduled after the deadline"
        timeout = request.extensions["timeout"]
        assert timeout["read"] <= min(1, 25 - elapsed)
        assert max(timeout.values()) <= 25 - elapsed
        if str(request.url) == ARCHIVE:
            elapsed += archive_delay
            return html(ARCHIVE_HTML)
        if str(request.url) == PREVIEW:
            elapsed += preview_delay
            return html(ISSUE_HTML)
        assert str(request.url) == ARCHIVE + "/314"
        attempts.append(timeout)
        elapsed += timeout["read"]
        raise httpx.ReadTimeout("slow preview")

    result = run_refresh(store, respond)
    assert elapsed == 25
    assert [t["read"] for t in attempts] == expected_timeouts
    assert result.status.state == "fresh"
    assert result.status.warning_count == 2
    assert {s.issue_title for s in result.signals} == {"Issue 315: Queues & limits"}


def test_partial_refresh_matches_preview_urls_across_renames_and_duplicate_titles(store):
    def initial(request):
        if str(request.url) == ARCHIVE:
            return html('<a href="/p/1">Issue 1</a><a href="/p/2">Issue 2</a>'
                        '<a href="/p/10">Issue 10</a>')
        if request.url.path == "/p/1":
            return html('<a href="https://example.org/a">A</a><a href="https://example.org/b">B</a>')
        return html('<a href="https://example.org/old">Old title</a>')

    cached = run_refresh(store, initial)
    assert len(cached.signals) == 4
    attempts = []

    def partial_refresh(request):
        attempts.append(request.url.path)
        if str(request.url) == ARCHIVE:
            return html(
                '<a href="/p/1#new">Updates</a><a href="/p/2">Updates</a>'
                '<a href="https://DEARARCHITECTS.xyz:443/p/1#again">Duplicate</a>'
            )
        if request.url.path == "/p/2":
            return html('<a href="https://example.org/new">New title</a>')
        raise httpx.ReadTimeout("unavailable")

    result = run_refresh(store, partial_refresh)
    assert attempts == ["/archive", "/p/1", "/p/1", "/p/2"]
    assert result.status.state == "fresh"
    assert result.status.warning_count == 1
    assert result.signals[:2] == cached.signals[:2]
    assert [(s.issue_url.path, s.title) for s in result.signals[2:]] == [("/p/2", "New title")]
    assert result.signals[-1].fetched_at == result.status.fetched_at
    assert result == store.snapshot("dear-architects")


@pytest.mark.parametrize("failure", ["timeout", "connect", 502, 503, 504])
def test_transient_error_retries_once_then_recovers(store, failure):
    requests = []

    def respond(request):
        requests.append(str(request.url))
        if len(requests) == 1:
            if failure == "timeout":
                raise httpx.ReadTimeout("timed out")
            if failure == "connect":
                raise httpx.ConnectError("offline")
            return httpx.Response(failure)
        if str(request.url) == ARCHIVE:
            return html(f'<a href="{PREVIEW}">Issue 315</a>')
        return html(ISSUE_HTML)

    result = run_refresh(store, respond)
    assert requests == [ARCHIVE, ARCHIVE, PREVIEW]
    assert result.status.state == "fresh"
    assert result.status.warning_count == 0


@pytest.mark.parametrize(
    ("failure", "attempts", "error"),
    [
        ("timeout", 2, "timeout"),
        (503, 2, "503"),
        (500, 1, "500"),
        (302, 1, "redirect"),
        ("json", 1, "content-type"),
        ("empty", 1, "parse"),
    ],
)
def test_archive_failure_preserves_last_known_good(store, failure, attempts, error):
    cached = run_refresh(store, lambda r: html(ARCHIVE_HTML if str(r.url) == ARCHIVE else ISSUE_HTML))
    requests = []

    def respond(request):
        requests.append(str(request.url))
        if failure == "timeout":
            raise httpx.ReadTimeout("Subscriber-only diagnostic")
        if failure == "json":
            return httpx.Response(200, json={"content": ARCHIVE_HTML})
        if failure == "empty":
            return html("<main>No issues</main>")
        return httpx.Response(failure, headers={"Location": PREVIEW})

    result = run_refresh(store, respond)
    assert requests == [ARCHIVE] * attempts
    assert result.status.state == "stale"
    assert error in result.status.error
    assert "Subscriber-only" not in result.model_dump_json()
    assert result.status.fetched_at == cached.status.fetched_at
    assert result.signals == cached.signals == store.list_signals()


def test_no_usable_issues_is_not_a_fresh_empty_result(store):
    def respond(request):
        if str(request.url) == ARCHIVE:
            return html(ARCHIVE_HTML)
        if str(request.url) == PREVIEW:
            raise httpx.ConnectTimeout("offline")
        if request.url.path == "/p/313":
            return html("<p>Subscriber-only body</p>")
        return httpx.Response(200, json={"body": ISSUE_HTML})

    result = run_refresh(store, respond)
    assert result.status.state == "unavailable"
    assert result.status.warning_count == 3
    assert not result.signals


@pytest.mark.parametrize("url", [
    "http://deararchitects.xyz/archive",
    "https://deararchitects.xyz.example.org/archive",
    "https://name@deararchitects.xyz/archive",
    "https://deararchitects.xyz:8000/archive",
])
def test_invalid_archive_url_never_requested(store, monkeypatch, tmp_path, url):
    config = json.loads(refresh.SOURCE_CONFIG.read_text())
    config["primary_source"]["archive_url"] = url
    path = tmp_path / "source_config.json"
    path.write_text(json.dumps(config))
    monkeypatch.setattr(refresh, "SOURCE_CONFIG", path)

    result = run_refresh(store, lambda r: pytest.fail(f"Unexpected request: {r.url}"))
    assert result.status.state == "unavailable"
    assert "not allowed" in result.status.error


def configure_limits(monkeypatch, tmp_path, **limits):
    config = json.loads(refresh.SOURCE_CONFIG.read_text())
    config.update(limits)
    path = tmp_path / "source_config.json"
    path.write_text(json.dumps(config))
    monkeypatch.setattr(refresh, "SOURCE_CONFIG", path)


@pytest.mark.parametrize(
    ("max_issues", "max_links", "issues", "links"),
    [(25, 12, 20, 10), (2, 1, 2, 1)],
)
def test_refresh_caps_issues_and_links_per_issue(
    store, monkeypatch, tmp_path, max_issues, max_links, issues, links,
):
    configure_limits(monkeypatch, tmp_path, max_issues=max_issues, max_links_per_issue=max_links)
    requests = []

    def respond(request):
        requests.append(str(request.url))
        if str(request.url) == ARCHIVE:
            return html("".join(f'<a href="/p/{i}">Issue {i}</a>' for i in range(25)))
        return html("".join(f'<a href="https://example.org/{i}">Link {i}</a>' for i in range(12)))

    result = run_refresh(store, respond)
    assert len(requests) == 1 + issues
    assert [(s.issue_title, s.title) for s in result.signals] == [
        (f"Issue {i}", f"Link {j}") for i in range(issues) for j in range(links)
    ]


@pytest.mark.parametrize("key", ["max_issues", "max_links_per_issue"])
@pytest.mark.parametrize("value", [-1, True, 1.5, "12", None])
def test_invalid_limits_are_rejected_before_fetch(store, monkeypatch, tmp_path, key, value):
    configure_limits(monkeypatch, tmp_path, **{key: value})
    with pytest.raises(ValueError, match=key):
        run_refresh(store, lambda r: pytest.fail(f"Unexpected request: {r.url}"))


def test_api_refresh_filter_and_stale_cache(api, monkeypatch):
    offline = False

    def respond(request):
        if offline:
            raise httpx.ReadTimeout("offline")
        if str(request.url) == ARCHIVE:
            return html(f'<a href="{PREVIEW}">Issue 315</a>')
        return html(ISSUE_HTML.replace("Cache   budgets", "From microservices to AI agents"))

    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        monkeypatch.setattr(main, "refresh_archive", partial(refresh.refresh_archive, client=http))
        assert api.get("/api/refresh-status").json()["state"] == "unavailable"
        response = api.post("/api/refresh")
        assert response.status_code == 200
        assert "Subscriber-only" not in response.text
        result = response.json()
        assert result["status"]["state"] == "fresh"
        assert api.get("/api/signals").json() == result["signals"]
        filtered = api.get("/api/signals", params={"topic": "AI application architecture"})
        assert [s["title"] for s in filtered.json()] == ["From microservices to AI agents"]
        assert api.get("/api/signals", params={"topic": "x" * 51}).status_code == 422

        offline = True
        stale = api.post("/api/refresh").json()
        assert stale["status"]["state"] == "stale"
        assert api.get("/api/refresh-status").json() == stale["status"]
        assert stale["signals"] == result["signals"] == api.get("/api/signals").json()


def test_classification_uses_latest_stored_title_not_request_or_id(api, store):
    def respond(request):
        if str(request.url) == ARCHIVE:
            return html(f'<a href="{PREVIEW}">{issue_title}</a>')
        return html(f'<a href="https://example.org/item">{title}</a><p>Subscriber-only</p>')

    issue_title = "Issue 315"
    title = "Saga and bulkhead patterns"
    signal_id = run_refresh(store, respond).signals[0].id
    payload = {"signal_id": signal_id, "classification": "tradeoff", "title": "Not authoritative"}
    assert api.post("/api/classifications", json=payload).json()["reference_classification"] == "pattern"

    issue_title = "Renamed issue"
    title = "The future of revolutionary AI"
    run_refresh(store, respond)
    assert api.get("/api/signals").json()[0]["issue_url"] == PREVIEW
    response = api.post("/api/classifications", json=payload)
    assert response.status_code == 200
    assert "Subscriber-only" not in response.text
    result = response.json()
    assert result["signal_id"] == signal_id
    assert result["reference_classification"] == "hype"
    assert result["learner_classification"] == "tradeoff"
    assert REFERENCE_DISCLAIMER in result["explanation"]


def test_classification_checks_expected_title_only_when_supplied(api, store):
    def respond(request):
        return html(ARCHIVE_HTML if str(request.url) == ARCHIVE else ISSUE_HTML)

    signal = run_refresh(store, respond).signals[0]
    payload = {"signal_id": signal.id, "classification": "pattern"}
    path = "/api/classifications"
    conflict = api.post(path, json={**payload, "expected_title": "An older title"})
    assert conflict.status_code == 409
    assert "reference_classification" not in conflict.json()

    matched = api.post(path, json={**payload, "expected_title": signal.title})
    legacy = api.post(path, json=payload)
    assert matched.status_code == legacy.status_code == 200
    assert matched.json() == legacy.json()


def test_classifications_reject_unknown_signal_or_invalid_choice(api):
    payload = {"signal_id": "missing", "classification": "pattern"}
    assert api.post("/api/classifications", json=payload).status_code == 404
    payload["classification"] = "unknown"
    assert api.post("/api/classifications", json=payload).status_code == 422
