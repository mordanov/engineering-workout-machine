import json
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic

import httpx
from bs4.exceptions import ParserRejectedMarkup

from app.archive_adapter import parse_archive, parse_issue
from app.classification import classify_topic
from app.signal_contracts import RefreshResult
from app.store import SignalStore

SOURCE_CONFIG = Path(__file__).resolve().parents[1] / "source_config.json"
OVERALL_REFRESH_DEADLINE_SECONDS = 25
MAX_HTML_BYTES = 2 * 1024 * 1024
PARSE_ERRORS = (ValueError, ParserRejectedMarkup, RecursionError)


class _FetchError(Exception):
    """A safe error category for source status, never response content."""


def _bounded_limit(config: dict[str, object], key: str, maximum: int) -> int:
    value = config.get(key)
    if type(value) is not int or value < 0:
        raise ValueError(f"{key} must be a non-negative integer")
    return min(value, maximum)


def _remaining(deadline: float) -> float:
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise _FetchError("refresh deadline exceeded")
    return remaining


def _read_html(response: httpx.Response, deadline: float) -> str:
    if response.is_redirect:
        raise _FetchError(f"redirect rejected (HTTP {response.status_code})")
    if not response.is_success:
        raise _FetchError(f"HTTP {response.status_code}")
    content_type = response.headers.get("content-type", "").partition(";")[0].strip().lower()
    if content_type != "text/html":
        raise _FetchError("unexpected content-type")
    length = response.headers.get("content-length", "")
    if length.isdecimal() and int(length) > MAX_HTML_BYTES:
        raise _FetchError("response too large")

    body = bytearray()
    chunks = response.iter_bytes()
    timeout = response.request.extensions["timeout"]
    while True:
        timeout["read"] = min(timeout["read"], _remaining(deadline))
        chunk = next(chunks, None)
        _remaining(deadline)
        if chunk is None:
            break
        if response.num_bytes_downloaded > MAX_HTML_BYTES or len(body) + len(chunk) > MAX_HTML_BYTES:
            raise _FetchError("response too large")
        body.extend(chunk)
    return body.decode(response.encoding or "utf-8", errors="replace")


def _fetch_html(
    client: httpx.Client, address: str, hosts: set[str], timeout: httpx.Timeout, deadline: float,
) -> str:
    try:
        url = httpx.URL(address)
        if url.scheme != "https" or url.host not in hosts or url.userinfo or url.port is not None:
            raise _FetchError("source URL not allowed")
        for attempt in range(2):
            remaining = _remaining(deadline)
            bounded = httpx.Timeout(
                min(timeout.read, remaining),
                connect=min(timeout.connect, remaining),
                read=min(1, timeout.read, remaining),
            )
            try:
                with client.stream("GET", url, timeout=bounded, follow_redirects=False) as response:
                    _remaining(deadline)
                    if attempt == 0 and response.status_code in (502, 503, 504):
                        continue
                    return _read_html(response, deadline)
            except (httpx.ConnectError, httpx.TimeoutException):
                if attempt:
                    raise
    except httpx.InvalidURL as exc:
        raise _FetchError("source URL not allowed") from exc
    except httpx.TimeoutException as exc:
        raise _FetchError("timeout") from exc
    except httpx.ConnectError as exc:
        raise _FetchError("connection error") from exc
    except httpx.RequestError as exc:
        raise _FetchError("transport error") from exc


def refresh_archive(store: SignalStore, *, client: httpx.Client | None = None) -> RefreshResult:
    deadline = monotonic() + OVERALL_REFRESH_DEADLINE_SECONDS
    config = json.loads(SOURCE_CONFIG.read_text(encoding="utf-8"))
    max_issues = _bounded_limit(config, "max_issues", 20)
    max_links = _bounded_limit(config, "max_links_per_issue", 10)
    source = config["primary_source"]["id"]
    archive_url = config["primary_source"]["archive_url"]
    hosts = {host.lower() for host in config["allow_hosts"]}
    timeout = httpx.Timeout(config["read_timeout_seconds"], connect=config["connect_timeout_seconds"])
    observed_at = datetime.now(UTC).isoformat()
    context = nullcontext(client) if client is not None else httpx.Client(follow_redirects=False)
    with context as http:
        try:
            archive = _fetch_html(http, archive_url, hosts, timeout, deadline)
            issues = parse_archive(archive, archive_url, hosts, max_issues)
        except _FetchError as exc:
            return store.record_source_failure(source, str(exc), observed_at=observed_at)
        except PARSE_ERRORS:
            issues = []
        if not issues:
            return store.record_source_failure(source, "archive parse error", observed_at=observed_at)

        signals = []
        warnings = len(issues)
        for issue in issues:
            if monotonic() >= deadline:
                break
            try:
                preview = _fetch_html(http, str(issue.url), hosts, timeout, deadline)
                batch = parse_issue(
                    preview, issue.title, issue.url, max_links=max_links, fetched_at=observed_at,
                )
            except (_FetchError, *PARSE_ERRORS):
                batch = []
            if not batch:
                continue
            warnings -= 1
            for signal in batch:
                classification = classify_topic(signal.title)
                signal.topics = classification.topics
                signal.categorization_confidence = classification.confidence
                signals.append(signal)

    if not signals:
        return store.record_source_failure(
            source, "no usable issues", observed_at=observed_at, warning_count=warnings,
        )
    return store.replace_signals(
        signals, source=source, warning_count=warnings, observed_at=observed_at,
        issue_urls=[issue.url for issue in issues], max_links_per_issue=max_links,
    )
