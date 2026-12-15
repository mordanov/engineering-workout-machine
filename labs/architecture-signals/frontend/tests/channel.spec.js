import { expect, test } from "@playwright/test";

const fresh = { state: "fresh", fetched_at: "2026-12-14T10:30:00Z", error: null, warning_count: 0 };
const ai = {
  id: "dear-architects-rag",
  source: "Dear Architects",
  issue_title: "Dear Architects #288: Building intelligent applications",
  issue_url: "https://preview.mailerlite.io/preview/288",
  title: "A reusable pattern for retrieval augmented generation",
  url: "https://example.org/designs/rag",
  published_at: "2026-12-12T08:00:00Z",
  fetched_at: fresh.fetched_at,
  topics: ["AI application architecture", "Data platforms"],
  categorization_confidence: 0.85,
};
const data = {
  ...ai, id: "dear-architects-etl", title: "Streaming or batch ETL?",
  url: "https://example.org/etl", issue_title: null, published_at: null,
  issue_url: "https://preview.mailerlite.io/preview/287", topics: ["Data platforms"],
};
const cards = [data, ai];
const disclaimer = "Educational reference, not the original author's classification.";
const explanation = "The title uses reusable or proven architecture-pattern vocabulary.";
const reference = {
  signal_id: ai.id, learner_classification: "tradeoff", reference_classification: "pattern",
  explanation: `Learner classification: tradeoff. Reference classification: pattern. ${explanation} Educational reference, not the original author's classification.`,
};

async function openChannel(page, overrides = {}) {
  const handlers = {
    "GET /api/signals": (route) => route.fulfill({ json: cards }),
    "GET /api/refresh-status": (route) => route.fulfill({ json: fresh }),
    ...overrides,
  };
  await page.clock.install({ time: new Date("2026-12-15T10:30:00Z") });
  await page.route("**/api/**", (route) => {
    const request = route.request();
    const handler = handlers[`${request.method()} ${new URL(request.url()).pathname}`];
    return handler ? handler(route) : route.fulfill({ status: 404 });
  });
  await page.goto("/");
}

const banner = (page) => page.getByRole("region", { name: /freshness/i });
const refresh = (page) => page.getByRole("button", { name: /refresh/i });
const aiCard = (page) => page.getByRole("article", { name: ai.title });

test("attributes issues separately from resources and keeps metadata readable", async ({ page }) => {
  await openChannel(page);
  const card = aiCard(page);
  await expect(card).toContainText(ai.issue_title);
  await expect(card).toContainText(/85% confidence/i);
  await expect(card).toContainText(ai.topics[0]);
  await expect(card.locator(`time[datetime="${ai.fetched_at}"]`)).toBeVisible();
  await expect(card.locator(`time[datetime="${ai.published_at}"]`)).toBeVisible();
  for (const [name, url] of [
    [ai.source, "https://deararchitects.xyz/"], [/issue preview/i, ai.issue_url], [ai.title, ai.url],
  ]) {
    const link = card.getByRole("link", { name });
    await expect(link).toHaveAttribute("href", url);
    await expect(link).toHaveAttribute("target", "_blank");
    await expect(link).toHaveAttribute("rel", /noopener noreferrer/);
  }
  const untitled = page.getByRole("article", { name: data.title });
  await expect(untitled.getByRole("link", { name: /issue preview/i })).toHaveAttribute("href", data.issue_url);
  await expect(untitled).not.toContainText(/Invalid Date|1970|null/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("filters by topic and compares a learner choice using the stored signal ID", async ({ page }) => {
  let submitted;
  await openChannel(page, {
    "POST /api/classifications": (route) => {
      submitted = route.request().postDataJSON();
      return route.fulfill({ json: reference });
    },
  });
  await expect(page.getByRole("article")).toHaveCount(2);
  await page.getByRole("combobox", { name: /topic/i }).selectOption(ai.topics[0]);
  await expect(page.getByRole("article")).toHaveCount(1);
  const card = aiCard(page);
  const submit = card.getByRole("button", { name: /compare/i });
  await expect(submit).toBeDisabled();
  await expect(card.getByRole("radio")).toHaveCount(3);
  await card.getByRole("radio", { name: "Tradeoff" }).check();
  await submit.click();
  await expect(card).toContainText(explanation);
  expect(submitted).toEqual({ signal_id: ai.id, expected_title: ai.title, classification: "tradeoff" });
  await expect(card).toContainText(/reference classification: pattern/i);
  await expect(card.getByText(disclaimer, { exact: true })).toBeVisible();
  await expect(card.getByText(/Educational reference/)).toHaveCount(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await card.getByRole("radio", { name: "Hype" }).check();
  await expect(card).not.toContainText(explanation);
});

test("a partial refresh marks only retained older cards as stale snapshots", async ({ page }) => {
  const status = { ...fresh, fetched_at: "2026-12-15T10:30:00Z", warning_count: 1 };
  const current = { ...ai, fetched_at: "2026-12-15T11:30:00+01:00" };
  await openChannel(page, {
    "POST /api/refresh": (route) => route.fulfill({ json: { status, signals: [data, current] } }),
  });
  await refresh(page).click();
  await expect(banner(page)).toContainText(/fresh.*1 warning/i);
  await expect(page.getByRole("article", { name: data.title })).toContainText("Stale snapshot");
  await expect(aiCard(page).getByText("Fresh", { exact: true })).toBeVisible();
});

test("a stale source snapshot keeps saved cards and reports warnings", async ({ page }) => {
  const status = { ...fresh, state: "stale", error: "archive parse error", warning_count: 2 };
  await openChannel(page, {
    "POST /api/refresh": (route) => route.fulfill({ json: { status, signals: cards } }),
  });
  await refresh(page).click();
  await expect(banner(page)).toContainText(/stale.*archive parse error.*2 warnings/i);
  await expect(aiCard(page)).toContainText(/stale/i);
});

test("an empty archive with no status can recover on refresh", async ({ page }) => {
  await openChannel(page, {
    "GET /api/signals": (route) => route.fulfill({ json: [] }),
    "GET /api/refresh-status": (route) => route.fulfill({ status: 502 }),
    "POST /api/refresh": (route) => route.fulfill({ json: { status: fresh, signals: cards } }),
  });
  await expect(banner(page)).toContainText(/unknown.*502/i);
  await expect(page.getByText(/no signals yet/i)).toBeVisible();
  await refresh(page).click();
  await expect(banner(page)).toContainText(/Dear Architects · fresh/i);
  await expect(page.getByRole("article")).toHaveCount(2);
});

test("a failed comparison can be retried and is cleared when the title changes", async ({ page }) => {
  const updated = { ...ai, title: "Is retrieval the future of AI?" };
  let missing = true;
  await openChannel(page, {
    "POST /api/classifications": (route) => missing
      ? route.fulfill({ status: 404 })
      : route.fulfill({ json: { ...reference, explanation } }),
    "POST /api/refresh": (route) => route.fulfill({ json: { status: fresh, signals: [updated] } }),
  });
  const card = aiCard(page);
  await card.getByRole("radio", { name: "Tradeoff" }).check();
  await card.getByRole("button", { name: /compare/i }).click();
  await expect(card.getByRole("alert")).toContainText("404");
  missing = false;
  await card.getByRole("button", { name: /compare/i }).click();
  await expect(card).toContainText(/reference classification: pattern/i);
  await expect(card.getByText(disclaimer, { exact: true })).toBeVisible();
  await refresh(page).click();
  const changed = page.getByRole("article", { name: updated.title });
  await expect(changed).toBeVisible();
  await expect(changed).not.toContainText(explanation);
});

test("a title change before refresh returns cannot classify the wrong title", async ({ page }) => {
  const updated = { ...ai, title: "AI agents are the future" };
  let delayed;
  let submitted;
  await openChannel(page, {
    "POST /api/refresh": (route) => { delayed = route; },
    "POST /api/classifications": (route) => {
      submitted = route.request().postDataJSON();
      return route.fulfill({ status: 409, json: { detail: "Signal title changed" } });
    },
  });
  await refresh(page).click();
  await expect.poll(() => Boolean(delayed)).toBe(true);
  const card = aiCard(page);
  await card.getByRole("radio", { name: "Tradeoff" }).check();
  await card.getByRole("button", { name: /compare/i }).click();
  await expect(card.getByRole("alert")).toContainText(/title changed.*refresh/i);
  expect(submitted.expected_title).toBe(ai.title);
  await expect(card).not.toContainText(disclaimer);
  await delayed.fulfill({ json: { status: fresh, signals: [updated] } });
  await expect(page.getByRole("article", { name: updated.title })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("unmounting a card aborts its pending comparison", async ({ page }) => {
  await openChannel(page, { "POST /api/classifications": () => {} });
  const card = page.getByRole("article", { name: data.title });
  await card.getByRole("radio", { name: "Hype" }).check();
  const started = page.waitForRequest("**/api/classifications");
  await card.getByRole("button", { name: /compare/i }).click();
  const request = await started;
  const aborted = page.waitForEvent("requestfailed", { predicate: (item) => item === request, timeout: 3000 });
  await page.getByRole("combobox", { name: /topic/i }).selectOption(ai.topics[0]);
  await aborted;
  await expect(card).toHaveCount(0);
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("a pending comparison disables resubmission and times out after 12 seconds", async ({ page }) => {
  await openChannel(page, { "POST /api/classifications": () => {} });
  const card = aiCard(page);
  await card.getByRole("radio", { name: "Pattern" }).check();
  const started = page.waitForRequest("**/api/classifications");
  await card.getByRole("button").click();
  await started;
  await page.clock.fastForward(11_000);
  await expect(card.getByRole("button")).toBeDisabled();
  await expect(card.getByRole("radio", { name: "Hype" })).toBeDisabled();
  await page.clock.fastForward(2_000);
  await expect(card.getByRole("alert")).toContainText(/timed out/i);
  await expect(card.getByRole("button")).toBeEnabled();
});

test("unknown freshness becomes stale after a failed refresh without dropping cards", async ({ page }) => {
  const loaded = page.waitForResponse("**/api/signals");
  await openChannel(page, {
    "GET /api/refresh-status": () => {},
    "POST /api/refresh": (route) => route.fulfill({ status: 503 }),
  });
  await (await loaded).finished();
  await page.clock.fastForward(13_000);
  await expect(banner(page)).toContainText(/unknown.*timed out/i);
  await expect(aiCard(page)).toBeVisible();
  await refresh(page).click();
  await expect(banner(page)).toContainText(/stale.*HTTP 503/i);
  await expect(banner(page).locator("time")).toHaveAttribute("datetime", ai.fetched_at);
  await expect(page.getByRole("article")).toHaveCount(2);
});

test("a 13-second refresh succeeds, with no duplicate request or blocked browsing", async ({ page }) => {
  const requests = [];
  await openChannel(page, { "POST /api/refresh": (route) => { requests.push(route); } });
  await refresh(page).click();
  await expect.poll(() => requests.length).toBe(1);
  await page.clock.fastForward(13_000);
  await expect(refresh(page)).toBeDisabled();
  await refresh(page).evaluate((button) => button.click());
  await page.getByRole("combobox", { name: /topic/i }).selectOption(ai.topics[0]);
  await expect(aiCard(page)).toBeVisible();
  const updated = { ...ai, title: "Design patterns for retrieval" };
  await requests[0].fulfill({ json: { status: fresh, signals: [data, updated] } });
  await expect(page.getByRole("article", { name: updated.title })).toBeVisible();
  await expect(page.getByRole("article")).toHaveCount(1);
  await expect(refresh(page)).toBeEnabled();
  expect(requests).toHaveLength(1);
});

test("a stalled refresh times out after 35 seconds, marks cached cards stale and allows retry", async ({ page }) => {
  let stalled = true;
  await openChannel(page, {
    "POST /api/refresh": (route) => {
      if (!stalled) return route.fulfill({ json: { status: fresh, signals: [data] } });
    },
  });
  await refresh(page).click();
  await page.clock.fastForward(34_000);
  await expect(refresh(page)).toBeDisabled();
  await page.clock.fastForward(2_000);
  await expect(banner(page)).toContainText(/stale.*timed out/i);
  await expect(aiCard(page)).toContainText(/stale/i);
  stalled = false;
  await refresh(page).click();
  await expect(page.getByRole("article")).toHaveCount(1);
  await expect(banner(page)).not.toContainText(/stale/i);
});
