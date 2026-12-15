import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main, refresh
from app.store import SignalStore

SOURCE = "learn-harness-engineering"
URL = "https://walkinglabs.github.io/learn-harness-engineering/en/"
HOME = (Path(__file__).parent / "fixtures/harness-home.html").read_text()


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "store", SignalStore(tmp_path / "signals.db"))
    with TestClient(main.app) as client:
        yield client


@pytest.fixture
def upstream(monkeypatch):
    replies = []

    def handle(request):
        assert str(request.url) == URL
        assert request.extensions["timeout"]["connect"] == 5
        assert request.extensions["timeout"]["read"] == 10
        reply = replies.pop(0)
        if isinstance(reply, httpx.RequestError):
            raise reply
        return reply

    with httpx.Client(transport=httpx.MockTransport(handle), follow_redirects=True) as client:
        monkeypatch.setattr(main, "refresh_sources", partial(main.refresh_sources, client=client))
        yield replies


def html(text=HOME):
    return httpx.Response(200, text=text, headers={"content-type": "text/html; charset=utf-8"})


def test_empty_cache_and_topic_limit(api):
    assert api.get("/api/signals").json() == []
    assert api.get("/api/refresh-status").json() == []
    assert api.get("/api/signals", params={"topic": "x" * 51}).status_code == 422


def test_refresh_keeps_valid_items_around_malformed_links_and_filters_by_topic(api, upstream):
    upstream.append(html())
    response = api.post("/api/refresh")
    assert response.status_code == 200
    result = response.json()
    first, second = result["signals"]
    assert first["url"] == URL + "lessons/context/"
    assert second["title"] == "Debugging & observability"
    assert first["source"] == second["source"] == SOURCE
    fetched_at = first["fetched_at"]
    assert second["fetched_at"] == fetched_at
    assert datetime.fromisoformat(fetched_at).tzinfo == UTC
    assert result["sources"] == [
        {"source": SOURCE, "state": "fresh", "fetched_at": fetched_at, "error": None, "warning_count": 4}
    ]
    assert api.get("/api/refresh-status").json() == result["sources"]
    assert api.get("/api/signals").json() == [first, second]
    assert api.get("/api/signals?topic=observability").json() == [second]
    assert api.get("/api/signals?topic=serv").json() == []


def test_refresh_does_not_mix_signals_and_status_from_concurrent_replacement(api, upstream, monkeypatch):
    path = main.store.path
    with closing(sqlite3.connect(path)) as db:
        # Allow the second connection to commit while the snapshot is still open.
        db.execute("PRAGMA journal_mode=WAL")
    peer = SignalStore(path)

    class InterleavingConnection(sqlite3.Connection):
        def execute(self, sql, parameters=()):
            if "SELECT data FROM source_status" in sql:
                original = peer.list_signals()[0]
                later = datetime.fromisoformat(original.fetched_at) + timedelta(seconds=1)
                newer = original.model_copy(update={"title": "Newer", "fetched_at": later.isoformat()})
                peer.replace_source(SOURCE, [newer])
            return super().execute(sql, parameters)

    monkeypatch.setattr(sqlite3, "connect", partial(sqlite3.connect, factory=InterleavingConnection))
    upstream.append(html())
    result = api.post("/api/refresh").json()
    assert peer.list_signals()[0].title == "Newer"
    assert result["signals"][0]["title"] == "Agent context and verification"
    assert result["sources"][0]["fetched_at"] == result["signals"][0]["fetched_at"]
    assert result["sources"][0]["warning_count"] == 4


@pytest.mark.parametrize("transient", [
    httpx.ConnectError("offline"),
    httpx.ConnectTimeout("timed out"),
    httpx.ReadTimeout("timed out"),
    httpx.Response(502),
    httpx.Response(503),
    httpx.Response(504),
])
def test_transient_failure_retries_once_and_publishes_success(api, upstream, transient):
    upstream.extend([transient, html('<a href="/new">New</a>')])
    result = api.post("/api/refresh").json()
    assert not upstream
    assert [item["title"] for item in result["signals"]] == ["New"]
    assert result["sources"][0]["state"] == "fresh"
    assert result["sources"][0]["error"] is None


@pytest.mark.parametrize(("failures", "error"), [
    ([httpx.ConnectError("offline"), httpx.ReadTimeout("slow")], "timeout"),
    ([httpx.Response(504), httpx.ConnectError("offline")], "connection error"),
    ([httpx.Response(502), httpx.Response(503)], "HTTP 503"),
    ([httpx.ReadError("connection reset")], "transport error"),
    ([httpx.Response(404)], "HTTP 404"),
    ([httpx.Response(429)], "HTTP 429"),
    ([httpx.Response(500)], "HTTP 500"),
    ([httpx.Response(302, headers={"location": "/again"})], "redirect rejected (HTTP 302)"),
    ([httpx.Response(307, headers={"location": "https://outside.example/"})], "redirect rejected (HTTP 307)"),
    ([httpx.Response(304)], "redirect rejected (HTTP 304)"),
    ([httpx.Response(200, text=HOME, headers={"content-type": "text/html-extra"})], "unexpected content-type"),
    ([httpx.Response(200, content=HOME.encode())], "unexpected content-type"),
    ([html("<p>No usable links</p>")], "parse error"),
])
def test_failed_refresh_preserves_previous_signals_and_fetch_time(api, upstream, failures, error):
    upstream.extend([html(), *failures])
    cached = api.post("/api/refresh").json()
    result = api.post("/api/refresh").json()

    assert not upstream
    assert result["signals"] == api.get("/api/signals").json() == cached["signals"]
    assert result["sources"] == api.get("/api/refresh-status").json() == [
        {**cached["sources"][0], "state": "stale", "error": error}
    ]


def test_first_failure_is_unavailable_until_success_replaces_the_cache(api, upstream):
    upstream.extend([httpx.ConnectTimeout("offline"), httpx.ReadTimeout("slow")])
    assert api.post("/api/refresh").json() == {
        "signals": [],
        "sources": [{
            "source": SOURCE, "state": "unavailable", "fetched_at": None, "error": "timeout",
            "warning_count": 0,
        }],
    }
    assert not upstream
    upstream.extend([html(), html('<a href="/new">New</a>')])
    assert len(api.post("/api/refresh").json()["signals"]) == 2
    result = api.post("/api/refresh").json()
    assert [item["title"] for item in result["signals"]] == ["New"]
    assert result["sources"][0]["state"] == "fresh"
    assert result["sources"][0]["error"] is None
    assert result["sources"][0]["warning_count"] == 0


@pytest.mark.parametrize("url", [
    "http://walkinglabs.github.io/",
    "https://sub.walkinglabs.github.io/",
    "https://walkinglabs.github.io.outside.example/",
    "https://guest@walkinglabs.github.io/",
    "https://walkinglabs.github.io:bad/",
])
def test_disallowed_url_is_never_requested_and_next_source_honors_limit(
    api, upstream, monkeypatch, tmp_path, url,
):
    config = json.loads(refresh.SOURCE_CONFIG.read_text())
    config["sources"].insert(0, {**config["sources"][0], "id": "blocked", "url": url})
    config["max_items_per_source"] = 1
    path = tmp_path / "source_config.json"
    path.write_text(json.dumps(config))
    monkeypatch.setattr(refresh, "SOURCE_CONFIG", path)
    upstream.append(html())

    result = api.post("/api/refresh").json()
    assert result["sources"][0] == {
        "source": "blocked", "state": "unavailable", "fetched_at": None, "error": "source URL not allowed",
        "warning_count": 0,
    }
    assert [item["url"] for item in result["signals"]] == [URL + "lessons/context/"]
