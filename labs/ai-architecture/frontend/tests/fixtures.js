// /api/scenarios supplies the defaults under both keys, not the full option set.
export const catalog = [
  {
    id: "batch-mvp",
    objective: "Establish the smallest architecture that moves daily sales data into an analytical workload.",
    context: "The learner has regular batch extracts, a small training process, and dashboards that read sales history.",
    required_concerns: ["batch_ingestion", "raw_storage", "processing", "analytical_serving"],
    prediction_question: "Which choices provide the required daily extracts, training runs, history, and dashboard queries?",
    default_choices: [
      { concern: "batch_ingestion", option: "managed-batch" },
      { concern: "raw_storage", option: "lake" },
      { concern: "processing", option: "orchestrated-jobs" },
      { concern: "analytical_serving", option: "warehouse" },
    ],
    counterexample: "Replace managed batch ingestion with scheduled scripts; the extracts remain possible, but retries are less visible.",
  },
  {
    id: "fresh-demand",
    objective: "Add intraday demand updates to an architecture that retains history and traces datasets.",
    context: "Demand changes between daily extracts, and the team needs both current signals and traceable source data.",
    required_concerns: ["batch_ingestion", "stream_ingestion", "raw_storage", "governance"],
    prediction_question: "Which ingestion and governance choices keep demand fresh while preserving lineage?",
    default_choices: [
      { concern: "batch_ingestion", option: "managed-batch" },
      { concern: "stream_ingestion", option: "event-stream" },
      { concern: "raw_storage", option: "lake" },
      { concern: "governance", option: "catalog-lineage" },
    ],
    counterexample: "Use micro-batching instead of a retained event stream; intraday updates arrive, but continuous delivery and replay are no longer fully represented.",
  },
  {
    id: "lean-serving",
    objective: "Serve low-latency forecasts without introducing a separate feature store.",
    context: "The model needs current features and predictions, but the team has limited capacity to operate another serving subsystem.",
    required_concerns: ["feature_serving", "model_serving"],
    prediction_question: "Which feature and serving choices preserve low latency with fewer moving parts?",
    default_choices: [
      { concern: "feature_serving", option: "embedded-features" },
      { concern: "model_serving", option: "realtime-api" },
    ],
    counterexample: "Add an online feature store; feature reads become a separate subsystem, which changes synchronization and operational work.",
  },
  {
    id: "governed",
    objective: "Compare a governed baseline with local data definitions.",
    context: "Daily extracts and historical inputs are needed, and the team is deciding how much lineage metadata to maintain.",
    required_concerns: ["batch_ingestion", "raw_storage", "governance"],
    prediction_question: "How does cataloged lineage change the traceability result compared with local schemas?",
    default_choices: [
      { concern: "batch_ingestion", option: "managed-batch" },
      { concern: "raw_storage", option: "lake" },
      { concern: "governance", option: "catalog-lineage" },
    ],
    counterexample: "Replace catalog and lineage with local schemas; daily extracts and history remain, but dataset traceability is no longer explicit.",
  },
  {
    id: "recovery",
    objective: "Design recovery behavior for batch failures and event backlog replay.",
    context: "Failures can interrupt scheduled work, and retained events or repeatable jobs may help restore processing.",
    required_concerns: ["batch_ingestion", "stream_ingestion", "raw_storage", "processing", "observability"],
    prediction_question: "Which choices combine repeatable processing, retained inputs, replay, and visible pipeline health?",
    default_choices: [
      { concern: "batch_ingestion", option: "scheduled-scripts" },
      { concern: "stream_ingestion", option: "event-stream" },
      { concern: "raw_storage", option: "lake" },
      { concern: "processing", option: "orchestrated-jobs" },
      { concern: "observability", option: "job-logs" },
    ],
    counterexample: "Swap scheduled scripts for managed batch; automatic retries become available, but the comparison may not include the same operational model.",
  },
  {
    id: "cost-reduction",
    objective: "Reduce idle serving costs while preserving BI, feature, and forecast outputs.",
    context: "The learner is comparing usage-based analytics and scheduled predictions with more continuously provisioned alternatives.",
    required_concerns: ["analytical_serving", "feature_serving", "model_serving"],
    prediction_question: "Which serving choices reduce idle capacity while keeping the required outputs available?",
    default_choices: [
      { concern: "analytical_serving", option: "lake-query" },
      { concern: "feature_serving", option: "embedded-features" },
      { concern: "model_serving", option: "forecast-table" },
    ],
    counterexample: "Choose a real-time API for on-demand predictions; latency can improve, but continuous serving capacity changes the cost profile.",
  },
].map((item) => ({ ...item, choices: item.default_choices }));

const batch = { id: "managed-batch", label: "Managed batch", group: "batch_ingestion" };
const daily = { requirement: "Daily sales extracts", status: "satisfied", explanation: "managed-batch provides daily extracts." };
const commonTradeoffs = [
  "Scores start at 50 and are bounded to 0–100 after all changes. Higher is better, including lower cost, lower latency and less operational complexity.",
  "managed-batch: Managed retries reduce operator work but add service fees. (cost -6, reliability +12, complexity +8)",
];

export const freshDemand = {
  nodes: [
    batch,
    { id: "event-stream", label: "Event stream", group: "stream_ingestion" },
    { id: "lake", label: "Raw data lake", group: "raw_storage" },
    { id: "catalog-lineage", label: "Catalog and lineage", group: "governance" },
  ],
  edges: [["managed-batch", "lake"], ["event-stream", "lake"], ["lake", "catalog-lineage"]],
  scores: { cost: 36, latency: 75, reliability: 82, governance: 80, complexity: 36 },
  requirements: [
    daily,
    { requirement: "Fresh demand signals", status: "satisfied", explanation: "event-stream provides intraday updates. event-stream provides continuous delivery." },
    { requirement: "Historical inputs", status: "satisfied", explanation: "lake provides retained history." },
    { requirement: "Traceable datasets", status: "satisfied", explanation: "catalog-lineage provides dataset inventory. catalog-lineage provides source lineage." },
  ],
  tradeoffs: [
    ...commonTradeoffs,
    "event-stream: A retained event log keeps demand current but requires backlog management. (cost -12, latency +25, reliability +8, complexity -12)",
    "lake: Keeping raw versions enables backfills but requires retention policies. (cost +8, reliability +8, complexity -4)",
    "catalog-lineage: Tracking sources makes transformations auditable but adds metadata work. (cost -4, reliability +4, governance +30, complexity -6)",
  ],
};

export const alternative = {
  nodes: [
    batch,
    { id: "micro-batch", label: "Micro-batch", group: "stream_ingestion" },
    { id: "staging-tables", label: "Latest staging tables", group: "raw_storage" },
    { id: "local-schemas", label: "Local schemas", group: "governance" },
  ],
  edges: [["managed-batch", "staging-tables"], ["micro-batch", "staging-tables"], ["staging-tables", "local-schemas"]],
  scores: { cost: 59, latency: 63, reliability: 48, governance: 40, complexity: 77 },
  requirements: [
    daily,
    { requirement: "Fresh demand signals", status: "partial", explanation: "micro-batch provides intraday updates. micro-batch lacks continuous delivery." },
    { requirement: "Historical inputs", status: "violated", explanation: "staging-tables lacks retained history." },
    { requirement: "Traceable datasets", status: "violated", explanation: "local-schemas lacks dataset inventory. local-schemas lacks source lineage." },
  ],
  tradeoffs: [
    ...commonTradeoffs,
    "micro-batch: Polling costs less than continuous ingestion but adds a refresh delay. (cost +6, latency +8, complexity +5)",
    "staging-tables: Replacing each snapshot simplifies reads but discards backfill inputs. (cost +5, latency +5, reliability -10, complexity +8)",
    "local-schemas: Local schemas are easy to maintain but do not trace data across jobs. (cost +4, reliability -4, governance -10, complexity +6)",
  ],
};

export const costReduction = {
  nodes: [
    { id: "lake-query", label: "On-demand lake queries", group: "analytical_serving" },
    { id: "embedded-features", label: "Model-local features", group: "feature_serving" },
    { id: "forecast-table", label: "Precomputed forecasts", group: "model_serving" },
  ],
  edges: [["embedded-features", "forecast-table"]],
  scores: { cost: 82, latency: 40, reliability: 55, governance: 50, complexity: 72 },
  requirements: [
    { requirement: "BI queries", status: "satisfied", explanation: "lake-query provides BI queries." },
    { requirement: "No separate feature store", status: "satisfied", explanation: "embedded-features provides model-local features." },
    { requirement: "Reduce idle serving costs", status: "satisfied", explanation: "lake-query provides usage-based queries. forecast-table provides scheduled inference." },
  ],
  tradeoffs: [
    commonTradeoffs[0],
    "lake-query: Intermittent queries avoid idle compute but scans can be slow. (cost +10, latency -8, complexity +4)",
    "embedded-features: Bundled features avoid a network hop but age between refreshes. (cost +10, latency +8, complexity +10)",
    "forecast-table: Scheduled predictions avoid idle servers but lag demand changes. (cost +12, latency -10, reliability +5, complexity +8)",
  ],
};
