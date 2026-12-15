from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, NavigableString, Tag
from pydantic import HttpUrl

from app.signal_contracts import ArchitectureSignal


@dataclass(frozen=True)
class IssuePreview:
    title: str
    url: HttpUrl


def _https_url(href: str, base: str | None = None) -> HttpUrl | None:
    href = href.strip().partition("#")[0]
    if not href or "\\" in href or any(c.isspace() or not c.isprintable() for c in href):
        return None
    try:
        parts = urlsplit(href)
        if parts.scheme and not parts.netloc:
            return None
        absolute = urljoin(base, href) if base else href
        if not absolute.lower().startswith("https://") or "@" in urlsplit(absolute).netloc:
            return None
        url = HttpUrl(absolute)
    except ValueError:
        return None
    # HttpUrl limits the input, but percent-encoding can grow its serialized form.
    return url if len(str(url)) <= 2083 else None


def _hidden(node: Tag) -> bool:
    style = "".join(node.get("style", "").casefold().split())
    return (
        node.has_attr("hidden")
        or node.get("aria-hidden", "").strip().casefold() == "true"
        or "display:none" in style
        or "visibility:hidden" in style
    )


def _inline_text(node: Tag) -> str:
    parts = []
    for child in node.children:
        if type(child) is NavigableString:
            parts.append(str(child))
        elif isinstance(child, Tag) and child.name in ("span", "em", "i", "strong", "b"):
            if not _hidden(child):
                parts.append(_inline_text(child))
    return " ".join(parts)


def _eligible(node: Tag) -> bool:
    excluded = ("a", "nav", "footer", "aside", "script", "style", "template", "noscript")
    return not _hidden(node) and not any(
        parent.name in excluded or _hidden(parent) for parent in node.parents
    )


def _linked_title(link: Tag, *, archive: bool = False) -> str | None:
    if not _eligible(link) or link.find("a"):
        return None
    text = link.get("title", "").strip()
    if not text:
        semantic = ("h1", "h2", "h3", "h4", "h5", "h6", "strong")
        headings = link.find_all(semantic, recursive=False)
        node = next((heading for heading in headings if not _hidden(heading)), None)
        if node is None and archive and "newsletter-card" in link.get("class", []):
            node = link.select_one(":scope > .newsletter-body > .newsletter-content > h4")
            if node and (_hidden(node) or any(_hidden(parent) for parent in node.parents)):
                return None
        if node is None and link.find_parent("table") and not link.find_parent(semantic):
            # MailerLite's unheaded table links are navigation, not resource titles.
            return None
        text = _inline_text(node or link)
    title = " ".join(text.split())
    return title if 0 < len(title) <= 200 else None


def parse_archive(
    html: str, archive_url: str, allowed_hosts: set[str], max_issues: int,
) -> list[IssuePreview]:
    base = _https_url(archive_url)
    if not base or base.host not in allowed_hosts or base.port != 443:
        return []
    issues = []
    seen = set()
    for link in BeautifulSoup(html, "html.parser").select("a[href]"):
        if len(issues) >= max_issues:
            break
        url = _https_url(link["href"], str(base))
        if not url or url.host not in allowed_hosts or url.port != 443 or url in seen:
            continue
        path = (url.path or "").rstrip("/")
        if not path.startswith(("/preview/", "/archive/", "/p/", "/issue/", "/issues/")):
            continue
        title = _linked_title(link, archive=True)
        if not title:
            continue
        issues.append(IssuePreview(title=title, url=url))
        seen.add(url)
    return issues


def parse_issue(
    html: str, issue_title: str | None, issue_url: str | HttpUrl, *,
    max_links: int, fetched_at: str | None = None,
) -> list[ArchitectureSignal]:
    preview = _https_url(str(issue_url))
    if not preview or preview.port != 443:
        raise ValueError("Expected an HTTPS issue preview URL")
    soup = BeautifulSoup(html, "html.parser")
    content = soup.find(lambda tag: tag.name == "article" and _eligible(tag)) or soup
    fetched_at = fetched_at or datetime.now(UTC).isoformat()
    issue_title = " ".join((issue_title or "").split()) or None
    signals = []
    seen = set()
    for link in content.css.iselect("a[href]"):
        if len(signals) >= max_links:
            break
        url = _https_url(link["href"])
        title = _linked_title(link)
        if not url or url in seen or not title:
            continue
        identity = f"{preview}\n{url}".encode()
        signals.append(ArchitectureSignal(
            id="dear-architects-" + sha256(identity).hexdigest(),
            issue_title=issue_title,
            issue_url=preview,
            title=title,
            url=url,
            source="Dear Architects",
            published_at=None,
            fetched_at=fetched_at,
            topics=[],
            categorization_confidence=0.0,
        ))
        seen.add(url)
    return signals
