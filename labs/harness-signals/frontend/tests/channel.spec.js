import { expect, test } from "@playwright/test";

const fresh = {
  source: "learn-harness-engineering",
  state: "fresh",
  fetched_at: "2026-12-14T12:00:00Z",
  warning_count: 0,
  error: null,
};
const stale = {
  source: "field-notes",
  state: "stale",
  fetched_at: "2026-12-01T12:00:00Z",
  warning_count: 2,
  error: "timeout",
};

function signal(id, title, topics, source = fresh) {
  return {
    id, title, topics,
    source: source.source,
    url: `https://example.org/${id}`,
    published_at: null,
    fetched_at: source.fetched_at,
    excerpt: `Read <strong>${title}</strong>`,
    confidence: 0.8,
  };
}

const cards = [
  signal("context", "Agent memory", ["context", "verification"]),
  { ...signal("tests", "Test feedback", ["verification"]), published_at: "2026-12-10T08:30:00Z" },
  signal("debug", "Tracing agents", ["observability"]),
  signal("limits", "Sandbox limits", ["constraints"]),
];
const cached = signal("loops", "Earlier feedback", ["verification", "control loops"], stale);

async function openChannel(page, { signals = cards, sources = [fresh], refresh } = {}) {
  await page.clock.install({ time: new Date("2026-12-15T00:00:00Z") });
  await page.route("**/api/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (request.method() === "POST" && path === "/api/refresh" && refresh) return refresh(route);
    if (request.method() === "GET" && path === "/api/signals") {
      return Array.isArray(signals) ? route.fulfill({ json: signals }) : signals(route);
    }
    if (request.method() === "GET" && path === "/api/refresh-status") {
      return Array.isArray(sources) ? route.fulfill({ json: sources }) : sources(route);
    }
    return route.fulfill({ status: 404 });
  });
  await page.goto("/");
}

async function expectNoOverflow(page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
}

test("shows attributed plain text, dates and topic-specific explanations", async ({ page }) => {
  await openChannel(page);
  const first = page.getByRole("article", { name: cards[0].title });
  await expect(first).toContainText(fresh.source);
  await expect(first).toContainText(/published\s*unknown/i);
  await expect(first).toContainText(/confidence\s*80%/i);
  await expect(first).toContainText(cards[0].excerpt);
  await expect(first.locator("strong", { hasText: cards[0].title })).toHaveCount(0);
  await expect(first.locator("time")).toHaveAttribute("datetime", fresh.fetched_at);
  const second = page.getByRole("article", { name: cards[1].title });
  await expect(second.locator(`time[datetime="${cards[1].published_at}"]`)).toBeVisible();
  await expect(first).toContainText(/why it matters.*context/i);
  await expect(second).toContainText(/why it matters.*test/i);
  await expect(page.getByRole("region", { name: /source status/i })).toContainText(/fresh/i);
  await expectNoOverflow(page);
});

test("each original opens its own URL in a new tab without sending a referrer", async ({ page }) => {
  await openChannel(page);
  for (const card of cards) {
    const original = page.getByRole("article", { name: card.title }).getByRole("link", { name: /original/i });
    await expect(original).toHaveAttribute("href", card.url);
    await expect(original).toHaveAttribute("target", "_blank");
    await expect(original).toHaveAttribute("rel", /\bnoreferrer\b/);
  }
});

test("combines topic and fetch age filters without losing stale cards", async ({ page }) => {
  await openChannel(page, { signals: [...cards, cached], sources: [fresh, stale] });
  const status = page.getByRole("region", { name: /source status/i });
  await expect(status).toContainText(/field-notes.*stale.*timeout/i);
  await expect(status).toContainText(/2 warnings/i);
  const articles = page.getByRole("article");
  await expect(articles).toHaveCount(5);
  await expect(articles.last()).toContainText(/stale/i);
  await page.getByLabel("Topic", { exact: true }).selectOption("verification");
  await expect(articles).toHaveCount(3);
  await page.getByLabel("Fetched within").selectOption({ label: "Last 7 days" });
  await expect(articles).toHaveCount(2);
  await page.getByLabel("Topic", { exact: true }).selectOption("control loops");
  await expect(page.getByText(/no signals match/i)).toBeVisible();
  await page.getByLabel("Fetched within").selectOption({ label: "Any time" });
  await expect(articles).toHaveCount(1);
  await expect(articles).toContainText(cached.title);
});

test("limits comparison to three with keyboard controls and allows replacement", async ({ page }) => {
  await openChannel(page);
  const boxes = page.getByRole("checkbox", { name: /compare/i });
  for (const i of [0, 1, 2]) await boxes.nth(i).press("Space");
  const comparison = page.getByRole("region", { name: /comparison/i });
  for (const item of cards.slice(0, 3)) await expect(comparison).toContainText(item.title);
  await expect(boxes.nth(3)).toBeDisabled();
  await expectNoOverflow(page);
  await boxes.first().uncheck();
  await boxes.nth(3).check();
  await expect(comparison).not.toContainText(cards[0].title);
  await expect(comparison).toContainText(cards[3].title);
});

test("removing a comparison works even when a filter hides the selected card", async ({ page }) => {
  await openChannel(page);
  const limits = page.getByRole("checkbox", { name: /Compare Sandbox limits/ });
  await limits.check();
  await page.getByLabel("Topic", { exact: true }).selectOption("verification");
  await expect(limits).toHaveCount(0);
  const comparison = page.getByRole("region", { name: /comparison/i });
  await comparison.getByRole("button", { name: /Remove Sandbox limits/ }).click();
  await expect(comparison).toHaveCount(0);
  await page.getByLabel("Topic", { exact: true }).selectOption("constraints");
  await expect(limits).not.toBeChecked();
});

test("duplicate titles have distinct article, original, compare and remove names", async ({ page }) => {
  const other = signal("another", cards[0].title, ["tooling"]);
  await openChannel(page, { signals: [cards[0], other] });
  const first = page.getByRole("article", { name: /Agent memory.*\/context/ });
  const second = page.getByRole("article", { name: /Agent memory.*\/another/ });
  await expect(first.getByRole("link", { name: /original.*\/context/i })).toHaveAttribute("href", cards[0].url);
  await expect(second.getByRole("link", { name: /original.*\/another/i })).toHaveAttribute("href", other.url);
  const compare = page.getByRole("checkbox", { name: /Compare Agent memory.*\/another/ });
  await compare.check();
  await expect(first.getByRole("checkbox")).not.toBeChecked();
  await first.getByRole("checkbox").check();
  await page.getByRole("button", { name: /Remove Agent memory.*\/another/ }).click();
  await expect(compare).not.toBeChecked();
  await expect(first.getByRole("checkbox")).toBeChecked();
});

test("refresh keeps browsing enabled, then replaces cards and shows source warnings", async ({ page }) => {
  let release;
  const pending = new Promise((resolve) => { release = resolve; });
  const updated = signal("tools", "Tool contracts", ["tooling"]);
  await openChannel(page, {
    refresh: async (route) => {
      await pending;
      await route.fulfill({ json: { signals: [updated], sources: [{ ...fresh, warning_count: 1 }] } });
    },
  });
  const button = page.getByRole("button", { name: /refresh/i });
  await button.click();
  await expect(button).toBeDisabled();
  await page.getByRole("checkbox").first().check();
  await expect(page.getByRole("region", { name: /comparison/i })).toContainText(cards[0].title);
  release();
  await expect(button).toBeEnabled();
  await expect(page.getByRole("article")).toContainText(updated.title);
  await expect(page.getByText(/1 warning\b/i)).toBeVisible();
  await expect(page.getByText(cards[0].title, { exact: true })).toHaveCount(0);
});

test("retains the last snapshot after a partial refresh and a failed request", async ({ page }) => {
  const unavailable = { ...fresh, state: "unavailable", fetched_at: null, error: "HTTP 502" };
  let attempt = 0;
  await openChannel(page, {
    signals: [cached],
    sources: [{ ...stale, state: "fresh", error: null }],
    refresh: (route) => ++attempt === 1
      ? route.fulfill({ json: { signals: [cached], sources: [stale, unavailable] } })
      : route.fulfill({ status: 503 }),
  });
  const button = page.getByRole("button", { name: /refresh/i });
  await button.click();
  const status = page.getByRole("region", { name: /source status/i });
  await expect(status).toContainText(/unavailable.*HTTP 502/i);
  await expect(status).toContainText(/stale.*timeout/i);
  await expect(page.getByRole("article")).toContainText(cached.title);
  await button.click();
  await expect(page.getByRole("alert")).toContainText(/refresh.*503/i);
  await expect(page.getByRole("article")).toContainText(cached.title);
  await expect(status).toContainText(/2 warnings/i);
  await expect(button).toBeEnabled();
  await expectNoOverflow(page);
});

test("starts both reads in parallel, reports errors and allows recovery", async ({ page }) => {
  const waiting = new Set();
  const hold = (route) => { waiting.add(route); };
  await openChannel(page, {
    signals: hold,
    sources: hold,
    refresh: (route) => route.fulfill({ json: { signals: cards, sources: [fresh] } }),
  });
  await expect(page.getByRole("status")).toContainText(/loading/i);
  await expect.poll(() => new Set([...waiting].map((route) => route.request().url())).size).toBe(2);
  for (const route of waiting) await route.fulfill({ status: 500 });
  await expect(page.getByRole("alert")).toContainText(/signals.*500/i);
  await page.getByRole("button", { name: /refresh/i }).click();
  await expect(page.getByRole("article")).toHaveCount(4);
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("a failed status lookup never hides successfully loaded signals", async ({ page }) => {
  await openChannel(page, { sources: (route) => route.fulfill({ status: 502 }) });
  await expect(page.getByRole("alert")).toContainText(/status.*502/i);
  await expect(page.getByRole("article")).toHaveCount(4);
});

test("a stalled initial status GET times out without hiding signals", async ({ page }) => {
  const loaded = page.waitForResponse("**/api/signals");
  await openChannel(page, { sources: () => {} });
  await loaded;
  await expect(page.getByRole("status")).toContainText(/loading/i);
  await page.clock.fastForward(13_000);
  await expect(page.getByRole("alert")).toContainText(/source status.*timed out/i);
  await expect(page.getByRole("article")).toHaveCount(4);
  await expect(page.getByRole("button", { name: /refresh/i })).toBeEnabled();
});

test("a stalled initial signals GET reports timeout and permits refresh", async ({ page }) => {
  const loaded = page.waitForResponse("**/api/refresh-status");
  await openChannel(page, {
    signals: () => {},
    refresh: (route) => route.fulfill({ json: { signals: cards, sources: [fresh] } }),
  });
  await loaded;
  await page.clock.fastForward(13_000);
  await expect(page.getByRole("alert")).toContainText(/signals.*timed out/i);
  await expect(page.getByRole("region", { name: /source status/i })).toContainText(fresh.source);
  await page.getByRole("button", { name: /refresh/i }).click();
  await expect(page.getByRole("article")).toHaveCount(4);
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("a refresh that succeeds after 13 seconds outlives the GET timeout", async ({ page }) => {
  let pending;
  await openChannel(page, { refresh: (route) => { pending = route; } });
  const button = page.getByRole("button", { name: /refresh/i });
  await button.click();
  await expect.poll(() => Boolean(pending)).toBe(true);
  await page.clock.fastForward(13_000);
  await expect(button).toBeDisabled();
  const updated = signal("retry", "Backend retry succeeded", ["control loops"]);
  await pending.fulfill({ json: { signals: [updated], sources: [fresh] } });
  await expect(page.getByRole("article")).toHaveCount(1);
  await expect(page.getByRole("article")).toContainText(updated.title);
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(button).toBeEnabled();
});

test("a stalled refresh aborts after the retry window, marks cards stale and allows retry", async ({ page }) => {
  let stalled = true;
  await openChannel(page, {
    refresh: (route) => {
      if (!stalled) return route.fulfill({ json: { signals: cards, sources: [fresh] } });
    },
  });
  const button = page.getByRole("button", { name: /refresh/i });
  const failed = page.waitForEvent("requestfailed", (request) => request.method() === "POST");
  await button.click();
  await expect(button).toBeDisabled();
  await page.clock.fastForward(31_000);
  await expect(button).toBeDisabled();
  await page.clock.fastForward(5_000);
  await expect(page.getByRole("alert")).toContainText(/refresh request failed: .*timed out/i);
  await failed;
  await expect(page.getByRole("article").first()).toContainText(/stale/i);
  stalled = false;
  await button.click();
  await expect(page.getByRole("article").first()).toContainText(/fresh/i);
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("failed refresh replaces all fresh badges while retaining cards and warning counts", async ({ page }) => {
  await openChannel(page, {
    sources: [{ ...fresh, warning_count: 3 }],
    refresh: (route) => route.fulfill({ status: 503 }),
  });
  const status = page.getByRole("region", { name: /source status/i });
  await expect(status).toContainText(/fresh/i);
  await page.getByRole("button", { name: /refresh/i }).click();
  await expect(status).toContainText(/stale.*Refresh request failed: HTTP 503.*3 warnings/i);
  await expect(page.getByText("fresh", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("article")).toHaveCount(4);
  await expect(page.getByRole("article").first()).toContainText(cards[0].title);
  await expect(page.getByRole("article").first()).toContainText(/stale/i);
});

test("failed refresh rebuilds one stale status per cached source after the status GET fails", async ({ page }) => {
  await openChannel(page, {
    signals: [...cards, cached],
    sources: (route) => route.fulfill({ status: 502 }),
    refresh: (route) => route.fulfill({ status: 503 }),
  });
  await expect(page.getByRole("alert")).toContainText(/status.*502/i);
  await page.getByRole("button", { name: /refresh/i }).click();
  const rows = page.getByRole("region", { name: /source status/i }).getByRole("listitem");
  await expect(rows).toHaveCount(2);
  for (const item of [fresh, stale]) {
    const row = rows.filter({ hasText: item.source });
    await expect(row).toContainText(/stale.*Refresh request failed: HTTP 503/i);
    await expect(row.locator("time")).toHaveAttribute("datetime", item.fetched_at);
  }
  await expect(page.getByRole("article")).toHaveCount(5);
  await expect(page.getByRole("article").getByText("stale", { exact: true })).toHaveCount(5);
});

test("failed refresh uses cached cards even if their status was unavailable", async ({ page }) => {
  await openChannel(page, {
    sources: [{ ...fresh, state: "unavailable", fetched_at: null, error: "timeout" }],
    refresh: (route) => route.fulfill({ status: 504 }),
  });
  await page.getByRole("button", { name: /refresh/i }).click();
  const status = page.getByRole("region", { name: /source status/i });
  await expect(status).toContainText(/stale.*Refresh request failed: HTTP 504/i);
  await expect(status.locator("time")).toHaveAttribute("datetime", fresh.fetched_at);
  await expect(page.getByRole("article").first()).toContainText(/stale/i);
});

test("failed refresh without cached cards or statuses shows unavailable", async ({ page }) => {
  await openChannel(page, {
    signals: [],
    sources: [],
    refresh: (route) => route.fulfill({ status: 503 }),
  });
  await page.getByRole("button", { name: /refresh/i }).click();
  await expect(page.getByRole("alert")).toContainText(/refresh request failed: HTTP 503/i);
  await expect(page.getByRole("region", { name: /source status/i })).toContainText(/unavailable/i);
  await expect(page.getByText(/unknown|showing cached/i)).toHaveCount(0);
});
