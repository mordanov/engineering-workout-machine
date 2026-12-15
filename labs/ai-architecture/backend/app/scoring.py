"""Deterministic teaching rules for the RetailPulse workload."""

from typing import NamedTuple, get_args

from app.architecture_contracts import (
    ArchitectureChoice,
    ArchitectureObservation,
    Concern,
    DiagramNode,
    RequirementResult,
    ScoreKey,
)


class OptionEffect(NamedTuple):
    concern: Concern
    label: str
    deltas: tuple[int, int, int, int, int]
    provides: set[str]
    tradeoff: str


# Deltas follow this order. Higher scores mean better outcomes on every axis.
SCORE_KEYS: tuple[ScoreKey, ...] = (
    "cost", "latency", "reliability", "governance", "complexity",
)
OPTION_EFFECTS = {
    "managed-batch": OptionEffect(
        "batch_ingestion", "Managed batch", (-6, 0, 12, 0, 8),
        {"daily extracts", "automatic retries"},
        "Managed retries reduce operator work but add service fees.",
    ),
    "scheduled-scripts": OptionEffect(
        "batch_ingestion", "Scheduled scripts", (8, 0, -8, 0, 2),
        {"daily extracts"},
        "A timer is inexpensive but failed extracts require intervention.",
    ),
    "event-stream": OptionEffect(
        "stream_ingestion", "Event stream", (-12, 25, 8, 0, -12),
        {"intraday updates", "continuous delivery", "event replay"},
        "A retained event log keeps demand current but requires backlog management.",
    ),
    "micro-batch": OptionEffect(
        "stream_ingestion", "Micro-batch", (6, 8, 0, 0, 5),
        {"intraday updates"},
        "Polling costs less than continuous ingestion but adds a refresh delay.",
    ),
    "lake": OptionEffect(
        "raw_storage", "Raw data lake", (8, 0, 8, 0, -4),
        {"retained history"},
        "Keeping raw versions enables backfills but requires retention policies.",
    ),
    "staging-tables": OptionEffect(
        "raw_storage", "Latest staging tables", (5, 5, -10, 0, 8),
        set(),
        "Replacing each snapshot simplifies reads but discards backfill inputs.",
    ),
    "orchestrated-jobs": OptionEffect(
        "processing", "Orchestrated jobs", (-8, 5, 12, 5, -6),
        {"scheduled training", "repeatable runs"},
        "Versioned workflows support reruns but require orchestration.",
    ),
    "sql-jobs": OptionEffect(
        "processing", "Scheduled SQL jobs", (8, -5, -4, 0, 6),
        {"scheduled training"},
        "Scheduled in-database training is simple but lacks versioned reruns.",
    ),
    "warehouse": OptionEffect(
        "analytical_serving", "Analytics warehouse", (-10, 8, 5, 5, 0),
        {"BI queries"},
        "Dedicated compute speeds up dashboards but costs money when idle.",
    ),
    "lake-query": OptionEffect(
        "analytical_serving", "On-demand lake queries", (10, -8, 0, 0, 4),
        {"BI queries", "usage-based queries"},
        "Intermittent queries avoid idle compute but scans can be slow.",
    ),
    "online-store": OptionEffect(
        "feature_serving", "Online feature store", (-14, 15, 5, 0, -12),
        {"fast feature reads"},
        "A separate store speeds up reads but needs synchronization.",
    ),
    "embedded-features": OptionEffect(
        "feature_serving", "Model-local features", (10, 8, 0, 0, 10),
        {"fast feature reads", "model-local features"},
        "Bundled features avoid a network hop but age between refreshes.",
    ),
    "realtime-api": OptionEffect(
        "model_serving", "Real-time forecast API", (-12, 20, 0, 0, -10),
        {"on-demand inference"},
        "Live inference responds to current inputs but needs warm capacity.",
    ),
    "forecast-table": OptionEffect(
        "model_serving", "Precomputed forecasts", (12, -10, 5, 0, 8),
        {"scheduled inference"},
        "Scheduled predictions avoid idle servers but lag demand changes.",
    ),
    "catalog-lineage": OptionEffect(
        "governance", "Catalog and lineage", (-4, 0, 4, 30, -6),
        {"dataset inventory", "source lineage"},
        "Tracking sources makes transformations auditable but adds metadata work.",
    ),
    "local-schemas": OptionEffect(
        "governance", "Local schemas", (4, 0, -4, -10, 6),
        set(),
        "Local schemas are easy to maintain but do not trace data across jobs.",
    ),
    "pipeline-slis": OptionEffect(
        "observability", "Pipeline SLIs", (-4, 0, 15, 0, -4),
        {"failure visibility", "freshness alerts"},
        "Freshness alerts catch silent delays but require maintained thresholds.",
    ),
    "job-logs": OptionEffect(
        "observability", "Job logs", (4, 0, -5, 0, 5),
        {"failure visibility"},
        "Logs record job failures but do not alert on stale data.",
    ),
}


class Requirement(NamedTuple):
    name: str
    needs: dict[Concern, tuple[str, ...]]


DAILY = Requirement("Daily sales extracts", {"batch_ingestion": ("daily extracts",)})
FRESH = Requirement(
    "Fresh demand signals", {"stream_ingestion": ("intraday updates", "continuous delivery")}
)
HISTORY = Requirement("Historical inputs", {"raw_storage": ("retained history",)})
TRAINING = Requirement("Scheduled model training", {"processing": ("scheduled training",)})
ANALYTICS = Requirement("BI queries", {"analytical_serving": ("BI queries",)})
TRACEABLE = Requirement(
    "Traceable datasets", {"governance": ("dataset inventory", "source lineage")}
)
HEALTH = Requirement(
    "Pipeline health", {"observability": ("failure visibility", "freshness alerts")}
)
FORECASTS = Requirement(
    "Low-latency demand forecasts",
    {"feature_serving": ("fast feature reads",), "model_serving": ("on-demand inference",)},
)
LEAN = Requirement(
    "No separate feature store", {"feature_serving": ("model-local features",)}
)
RECOVERY = Requirement(
    "Recover failed batches",
    {
        "batch_ingestion": ("automatic retries",),
        "raw_storage": ("retained history",),
        "processing": ("repeatable runs",),
    },
)
REPLAY = Requirement("Replay event backlog", {"stream_ingestion": ("event replay",)})
SAVINGS = Requirement(
    "Reduce idle serving costs",
    {"analytical_serving": ("usage-based queries",), "model_serving": ("scheduled inference",)},
)

SCENARIO_REQUIREMENTS = {
    "fresh-governed": (DAILY, FRESH, HISTORY, TRACEABLE, HEALTH),
    "batch-mvp": (DAILY, HISTORY, TRAINING, ANALYTICS),
    "fresh-demand": (DAILY, FRESH, HISTORY, TRACEABLE),
    "lean-serving": (FORECASTS, LEAN),
    "governed": (DAILY, HISTORY, TRACEABLE),
    "recovery": (RECOVERY, REPLAY, HEALTH),
    "cost-reduction": (ANALYTICS, LEAN, SAVINGS),
}

FLOW: tuple[tuple[Concern, Concern], ...] = (
    ("batch_ingestion", "raw_storage"),
    ("stream_ingestion", "raw_storage"),
    ("raw_storage", "processing"),
    ("processing", "analytical_serving"),
    ("processing", "feature_serving"),
    ("processing", "model_serving"),
    ("feature_serving", "model_serving"),
    ("raw_storage", "governance"),
    ("raw_storage", "observability"),
)


def _evaluate(rule: Requirement, selected: dict[Concern, str]) -> RequirementResult:
    evidence = []
    matches = []
    for concern, capabilities in rule.needs.items():
        option = selected[concern]
        for capability in capabilities:
            provided = capability in OPTION_EFFECTS[option].provides
            matches.append(provided)
            evidence.append(f"{option} {'provides' if provided else 'lacks'} {capability}.")
    return RequirementResult(
        requirement=rule.name,
        status="satisfied" if all(matches) else "partial" if any(matches) else "violated",
        explanation=" ".join(evidence),
    )


def score_architecture(
    scenario_id: str, choices: list[ArchitectureChoice]
) -> ArchitectureObservation:
    if scenario_id not in SCENARIO_REQUIREMENTS:
        raise ValueError(f"Unknown scenario: {scenario_id}")
    rules = SCENARIO_REQUIREMENTS[scenario_id]
    selected: dict[Concern, str] = {}
    for choice in choices:
        if choice.concern in selected:
            raise ValueError(f"Duplicate choice for {choice.concern}")
        effect = OPTION_EFFECTS.get(choice.option)
        if effect is None or effect.concern != choice.concern:
            raise ValueError(f"Invalid option {choice.option!r} for {choice.concern}")
        selected[choice.concern] = choice.option

    required = {concern for rule in rules for concern in rule.needs}
    missing = required - selected.keys()
    if missing:
        raise ValueError(f"Missing required concerns: {', '.join(sorted(missing))}")

    scores = {key: 50 for key in SCORE_KEYS}
    nodes = []
    tradeoffs = [
        "Scores start at 50 and are bounded to 0–100 after all changes. Higher is "
        "better, including lower cost, lower latency and less operational complexity."
    ]
    for concern in get_args(Concern):
        if concern not in selected:
            continue
        option = selected[concern]
        effect = OPTION_EFFECTS[option]
        nodes.append(DiagramNode(id=option, label=effect.label, group=concern))
        changes = []
        for key, delta in zip(SCORE_KEYS, effect.deltas, strict=True):
            scores[key] += delta
            if delta:
                changes.append(f"{key} {delta:+d}")
        tradeoffs.append(f"{option}: {effect.tradeoff} ({', '.join(changes)})")

    return ArchitectureObservation(
        nodes=nodes,
        edges=[
            (selected[source], selected[target])
            for source, target in FLOW
            if source in selected and target in selected
        ],
        scores={key: min(100, max(0, value)) for key, value in scores.items()},
        requirements=[_evaluate(rule, selected) for rule in rules],
        tradeoffs=tradeoffs,
    )
