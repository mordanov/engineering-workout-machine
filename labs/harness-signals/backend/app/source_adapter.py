import re
from hashlib import sha256
from urllib.parse import urldefrag, urljoin, urlsplit

from bs4 import BeautifulSoup
from pydantic import HttpUrl

from app.signal_contracts import Signal, parse_timestamp


TOPIC_KEYWORDS = {
    "constraints": {"constraints", "constraint", "environment", "sandbox"},
    "context": {"context", "state", "memory"},
    "verification": {"verification", "verify", "tests", "testing", "stopping"},
    "control loops": {"loop", "loops", "feedback"},
    "observability": {"observability", "debugging", "logging", "tracing"},
    "tooling": {"tools", "tool", "tooling", "harness", "harnesses"},
}


def parse_html_links(
    html: str,
    *,
    source: str,
    base_url: str,
    allowed_hosts: set[str],
    fetched_at: str,
    max_items: int = 30,
) -> list[Signal]:
    parse_timestamp(fetched_at)
    hosts = {host.lower() for host in allowed_hosts}
    soup = BeautifulSoup(html, "html.parser")
    signals = []
    seen = set()
    for link in soup.select("a[href]"):
        if len(signals) >= max_items:
            break
        href = link["href"].strip()
        text = " ".join(link.get_text(" ", strip=True).split())[:500].rstrip()
        if not text or not href or href.startswith("#") or re.search(r"[\s\\]", href):
            continue
        try:
            parts = urlsplit(href)
            if (parts.scheme or href.startswith("//")) and not parts.netloc:
                continue
            url = HttpUrl(urldefrag(urljoin(base_url, href)).url)
        except ValueError:
            continue
        if url.scheme != "https" or url.host not in hosts or url.username or url.password:
            continue
        if len(str(url)) > 2083 or url in seen:
            continue

        words = set(re.findall(r"\w+", text.casefold()))
        topics = [topic for topic, keywords in TOPIC_KEYWORDS.items() if words & keywords]
        try:
            signal = Signal(
                id=sha256(f"{source}\n{url}".encode()).hexdigest(),
                title=text,
                url=url,
                source=source,
                published_at=None,
                fetched_at=fetched_at,
                excerpt=text,
                topics=topics or ["harness"],
                confidence=0.8 if topics else 0.3,
            )
            signals.append(Signal.model_validate_json(signal.model_dump_json()))
        except ValueError:
            continue
        seen.add(url)
    return signals
