import json
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.signal_contracts import RefreshResult, SourceStatus
from app.source_adapter import parse_html_links_with_warnings
from app.store import SignalStore

SOURCE_CONFIG = Path(__file__).resolve().parents[1] / "source_config.json"


def _get_with_retry(client: httpx.Client, url: httpx.URL, timeout: httpx.Timeout) -> httpx.Response:
    try:
        response = client.get(url, follow_redirects=False, timeout=timeout)
    except (httpx.ConnectError, httpx.TimeoutException):
        pass
    else:
        if response.status_code not in (502, 503, 504):
            return response
    return client.get(url, follow_redirects=False, timeout=timeout)


def _refresh_source(
    store: SignalStore, client: httpx.Client, source: dict[str, str], observed_at: str,
    hosts: set[str], timeout: httpx.Timeout, max_items: int,
) -> str | None:
    try:
        url = httpx.URL(source["url"])
        if url.scheme != "https" or url.host not in hosts or url.userinfo:
            return "source URL not allowed"
        response = _get_with_retry(client, url, timeout)
    except httpx.InvalidURL:
        return "source URL not allowed"
    except httpx.TimeoutException:
        return "timeout"
    except httpx.ConnectError:
        return "connection error"
    except httpx.RequestError:
        return "transport error"

    if response.is_redirect:
        return f"redirect rejected (HTTP {response.status_code})"
    if not response.is_success:
        return f"HTTP {response.status_code}"
    content_type = response.headers.get("content-type", "").partition(";")[0].strip().lower()
    if content_type != "text/html":
        return "unexpected content-type"

    try:
        signals, warning_count = parse_html_links_with_warnings(
            response.text,
            source=source["id"],
            base_url=source["url"],
            allowed_hosts=hosts,
            fetched_at=observed_at,
            max_items=max_items,
        )
    except ValueError:
        return "parse error"
    if not signals:
        return "parse error"
    store.replace_source(source["id"], signals, warning_count=warning_count)
    return None


def refresh_sources(store: SignalStore, *, client: httpx.Client | None = None) -> RefreshResult:
    config = json.loads(SOURCE_CONFIG.read_text(encoding="utf-8"))
    hosts = {host.lower() for host in config["allow_hosts"]}
    timeout = httpx.Timeout(config["read_timeout_seconds"], connect=config["connect_timeout_seconds"])
    context = nullcontext(client) if client is not None else httpx.Client(
        follow_redirects=False, timeout=timeout,
    )
    with context as http:
        for source in config["sources"]:
            source_id = source["id"]
            observed_at = datetime.now(UTC).isoformat()
            error = _refresh_source(
                store, http, source, observed_at, hosts, timeout, config["max_items_per_source"],
            )
            if error:
                previous = store.get_source(source_id)
                status = SourceStatus(
                    source=source_id,
                    state="stale" if previous and previous.fetched_at else "unavailable",
                    fetched_at=None,
                    error=error,
                )
                store.record_source_failure(source_id, status, observed_at=observed_at)
    signals, sources = store.snapshot()
    return RefreshResult(signals=signals, sources=sources)
