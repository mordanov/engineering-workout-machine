import re
import unicodedata
from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, Field

from app.signal_contracts import LearnerClassificationResult


ClassificationKind = Literal["pattern", "tradeoff", "hype"]


class TopicClassification(BaseModel):
    topics: list[str]
    confidence: float = Field(ge=0.0, le=1.0)


TopicClassificationResult = TopicClassification


REFERENCE_DISCLAIMER = "Educational reference, not the original author's classification."
DISCLAIMER = REFERENCE_DISCLAIMER


TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "AI application architecture": (
        "ai",
        "ai agent",
        "ai agents",
        "artificial intelligence",
        "machine learning",
        "deep learning",
        "llm",
        "llmops",
        "mlops",
        "large language model",
        "foundation model",
        "generative ai",
        "genai",
        "agent",
        "agents",
        "agentic",
        "model serving",
        "inference",
        "rag",
        "retrieval augmented",
        "embedding",
        "vector database",
        "vector store",
        "prompt",
        "copilot",
        "chatbot",
        "neural",
        "nlp",
        "mcp",
    ),
    "Data platforms": (
        "data platform",
        "data platforms",
        "data mesh",
        "data lake",
        "lakehouse",
        "data warehouse",
        "warehouse",
        "analytics",
        "etl",
        "elt",
        "data pipeline",
        "data pipelines",
        "dataset",
        "datasets",
        "data set",
        "data sets",
        "streaming",
        "kafka",
        "flink",
        "spark",
        "database",
        "postgres",
        "sql",
        "data catalog",
        "catalog",
        "lineage",
        "feature store",
    ),
    "Distributed systems": (
        "microservice",
        "microservices",
        "distributed",
        "event driven",
        "event-driven",
        "pub sub",
        "queue",
        "queues",
        "broker",
        "consistency",
        "consensus",
        "replication",
        "partition",
        "sharding",
        "load balancer",
        "service mesh",
        "circuit breaker",
        "saga",
        "choreography",
        "orchestration",
        "retry",
        "timeouts",
        "fault tolerance",
        "failover",
        "availability",
        "cache",
        "caching",
        "rpc",
        "api gateway",
        "backpressure",
        "concurrency",
        "scheduler",
    ),
    "Platform engineering": (
        "platform engineering",
        "internal developer platform",
        "internal developer platforms",
        "developer platform",
        "developer portal",
        "developer portals",
        "idp",
        "devops",
        "devsecops",
        "kubernetes",
        "k8s",
        "container",
        "docker",
        "continuous delivery",
        "continuous integration",
        "ci cd",
        "terraform",
        "infrastructure",
        "observability",
        "deployment",
        "deploy",
        "golden path",
        "backstage",
        "sre",
        "site reliability",
        "self service",
        "developer experience",
        "automation",
        "build pipeline",
        "release",
    ),
    "Sociotechnical architecture": (
        "sociotechnical",
        "socio technical",
        "team topology",
        "team topologies",
        "conway",
        "organizational",
        "organisation",
        "organization",
        "team",
        "teams",
        "ownership",
        "culture",
        "collaboration",
        "communication",
        "cognitive load",
        "people",
        "human",
        "social",
    ),
    "Governance and decision practices": (
        "governance",
        "policy",
        "policies",
        "compliance",
        "audit",
        "security",
        "privacy",
        "risk",
        "regulation",
        "ethics",
        "ethical",
        "responsible ai",
        "accountability",
        "guardrail",
        "guardrails",
        "standards",
        "identity",
        "access control",
        "authorization",
        "threat",
        "gdpr",
    ),
}


CURATED_PATTERN_SIGNALS: tuple[str, ...] = (
    "pattern",
    "patterns",
    "proven",
    "reusable",
    "reference architecture",
    "blueprint",
    "design pattern",
    "canonical",
    "circuit breaker",
    "saga",
    "bulkhead",
    "strangler",
    "sidecar",
    "event sourcing",
    "cqrs",
    "outbox",
    "transactional outbox",
    "event driven",
    "event driven architecture",
    "hexagonal",
    "domain driven",
    "ddd",
    "clean architecture",
    "onion architecture",
    "modular monolith",
    "cache aside",
    "leader election",
    "api gateway",
    "backends for frontends",
    "bff",
)

CURATED_TRADEOFF_SIGNALS: tuple[str, ...] = (
    "versus",
    "vs",
    "or",
    "tradeoff",
    "trade off",
    "trade-off",
    "alternative",
    "alternatives",
    "constraint",
    "constraints",
    "choice",
    "compared",
    "comparison",
    "balance",
    "pros and cons",
    "benefits and costs",
    "cost",
    "latency",
    "throughput",
)

CURATED_HYPE_SIGNALS: tuple[str, ...] = (
    "future",
    "revolutionary",
    "game changing",
    "game-changing",
    "disruptive",
    "breakthrough",
    "unprecedented",
    "next generation",
    "next-generation",
    "ultimate",
    "cutting edge",
    "cutting-edge",
    "transformative",
    "hype",
    "trending",
    "trend",
    "boom",
    "promise",
    "promises",
    "replace",
    "guaranteed",
    "best in class",
    "best-of-breed",
    "superhuman",
    "paradigm shift",
    "inevitable",
)


def _normalize(value: object) -> str:
    if not isinstance(value, str):
        return ""
    normalized = unicodedata.normalize("NFKC", value).casefold()
    normalized = unicodedata.normalize("NFKC", normalized)
    normalized = "".join(
        char if unicodedata.category(char)[0] not in ("M",) else " "
        for char in normalized
    )
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized)
    return " ".join(normalized.split())


def _contains(normalized_text: str, phrase: str) -> bool:
    normalized_phrase = _normalize(phrase)
    if not normalized_text or not normalized_phrase:
        return False
    pattern = rf"(?<![a-z0-9]){re.escape(normalized_phrase)}(?![a-z0-9])"
    return re.search(pattern, normalized_text) is not None


def _extract_title(reference: object) -> str | None:
    if isinstance(reference, str):
        return reference
    if isinstance(reference, Mapping):
        value = reference.get("title")
        return value if isinstance(value, str) else None
    title = getattr(reference, "title", None)
    return title if isinstance(title, str) else None


def _required_title(reference: object) -> str:
    title = _extract_title(reference)
    if title is None:
        raise ValueError("A title is required")
    stripped = title.strip()
    if not stripped:
        raise ValueError("A title is required")
    return stripped


def classify_topic(title: object) -> TopicClassification:
    normalized = _normalize(title)
    if not normalized:
        return TopicClassification(topics=["Software architecture"], confidence=0.25)

    topics = [
        topic
        for topic, keywords in TOPIC_KEYWORDS.items()
        if any(_contains(normalized, keyword) for keyword in keywords)
    ]
    if not topics:
        return TopicClassification(topics=["Software architecture"], confidence=0.25)

    confidence_by_topic_count = {
        1: 0.82,
        2: 0.88,
        3: 0.92,
        4: 0.94,
        5: 0.95,
    }
    confidence = confidence_by_topic_count.get(
        len(topics),
        0.95,
    )
    return TopicClassification(topics=topics, confidence=confidence)


def reference_classification(title: object) -> ClassificationKind:
    title_text = _required_title(title)
    normalized = _normalize(title_text)

    has_pattern = any(
        _contains(normalized, signal) for signal in CURATED_PATTERN_SIGNALS
    )
    has_tradeoff = any(
        _contains(normalized, signal) for signal in CURATED_TRADEOFF_SIGNALS
    )
    has_hype = any(
        _contains(normalized, signal) for signal in CURATED_HYPE_SIGNALS
    )

    if has_hype and not has_tradeoff and not has_pattern:
        return "hype"
    if has_tradeoff:
        return "tradeoff"
    if has_pattern:
        return "pattern"
    if has_hype:
        return "hype"
    return "tradeoff"


def _learner_value(learner: object) -> object:
    if isinstance(learner, Mapping):
        if "classification" in learner:
            return learner["classification"]
        if "learner_classification" in learner:
            return learner["learner_classification"]
    for attribute in ("classification", "learner_classification"):
        value = getattr(learner, attribute, None)
        if value is not None:
            return value
    return learner


def compare_classification(
    signal_id: str,
    learner: object,
    title: object,
) -> LearnerClassificationResult:
    title_text = _required_title(title)
    reference_classification_value = reference_classification(title_text)

    learner_value = _learner_value(learner)
    reasons = {
        "pattern": (
            "The title uses reusable or proven architecture-pattern vocabulary."
        ),
        "tradeoff": (
            "The title explicitly presents alternatives or constraints, or it has "
            "no stronger pattern or hype signal."
        ),
        "hype": (
            "The title emphasizes a superlative, trend-only, or future claim rather "
            "than a demonstrated reusable design or explicit tradeoff."
        ),
    }
    explanation = (
        f"Learner classification: {learner_value}. "
        f"Reference classification: {reference_classification_value}. "
        f"{reasons[reference_classification_value]} "
        f"{REFERENCE_DISCLAIMER}"
    )

    return LearnerClassificationResult(
        signal_id=signal_id,
        learner_classification=learner_value,
        reference_classification=reference_classification_value,
        explanation=explanation,
    )
