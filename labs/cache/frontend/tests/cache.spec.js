import { expect, test } from "@playwright/test";

async function selectScenario(page, id) {
  await page.goto("/");
  await page.getByRole("combobox", { name: "Scenario" }).selectOption(id);
}

async function run(page, prediction) {
  await page.getByLabel("Your prediction").fill(prediction);
  await page.getByRole("button", { name: "Run", exact: true }).click();
}

test("one writer serves 40 readers; compare unprotected expiry on the same workload", async ({ page }) => {
  await selectScenario(page, "single-writer");
  await page.getByLabel("Concurrency").fill("40");
  await run(page, "Only one reader will fetch.");

  const metrics = page.getByRole("region", { name: "Observations" });
  await expect(metrics.getByLabel("Backend calls")).toHaveText("1");
  await expect(metrics.getByLabel("Stampedes")).toHaveText("0");
  await expect(page.getByText("lock-wait × 39")).toBeVisible();
  const table = page.getByRole("table", { name: "All events" });
  await expect(table.getByRole("columnheader")).toHaveText(["Time (ms)", "Request", "Event", "Key"]);
  await expect(table.getByRole("row")).toHaveCount(123);
  await expect(table.getByRole("row", { name: "1000 2 Waiting for writer (lock-wait) key-1" })).toBeVisible();
  await expect(table.getByRole("cell", { name: "Cache updated (cache-set)" })).toBeVisible();
  await expect(page.getByText(/Remove the writer protection/)).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);

  await page.getByRole("combobox", { name: "Strategy" }).selectOption("none");
  await expect(table).toHaveCount(0);
  const comparison = page.getByRole("table", { name: "Strategy comparison" });
  await expect(comparison.getByRole("columnheader", { name: "Baseline: single-writer" })).toBeVisible();
  await expect(comparison.getByRole("columnheader", { name: "Next run: none" })).toBeVisible();
  await run(page, "All 40 will fetch.");
  await expect(comparison.getByRole("columnheader", { name: "Current: none" })).toBeVisible();
  await expect(comparison.getByRole("row", { name: "Backend calls 1 40" })).toBeVisible();
  await expect(comparison.getByRole("row", { name: "Stampedes 0 1" })).toBeVisible();
  await expect(comparison.getByRole("row", { name: "p95 400 ms 400 ms" })).toBeVisible();
  await page.getByRole("combobox", { name: "Strategy" }).selectOption("stale-while-revalidate");
  await run(page, "Serve stale data immediately.");
  await expect(comparison.getByRole("row", { name: "p95 400 ms 0 ms" })).toBeVisible();
  await expect(comparison.getByRole("row", { name: "Backend calls 1 1" })).toBeVisible();
});

test("retains the first baseline across returning to the original strategy, lock and workload edits", async ({ page }) => {
  await selectScenario(page, "single-writer");
  await run(page, "One fetch.");
  await expect(page.getByRole("table", { name: "All events" })).toBeVisible();
  const strategy = page.getByRole("combobox", { name: "Strategy" });
  await strategy.selectOption("none");
  await strategy.selectOption("single-writer");
  const comparison = page.getByRole("table", { name: "Strategy comparison" });
  await expect(comparison.getByRole("row", { name: "Backend calls 1 —" })).toBeVisible();
  await page.getByLabel("Lock failure").check();
  await run(page, "Failed lock allows 40 fetches.");
  await expect(comparison.getByRole("row", { name: "Lock failure No Yes" })).toBeVisible();
  await expect(comparison.getByRole("row", { name: "Backend calls 1 40" })).toBeVisible();
  await page.getByLabel("Hot keys").fill("2");
  await expect(comparison.getByRole("row", { name: "Hot keys 1 2" })).toBeVisible();
  await page.getByLabel("Lock failure").uncheck();
  await run(page, "Two hot keys need two writers.");
  await expect(comparison.getByRole("row", { name: "Backend calls 1 2" })).toBeVisible();
  await page.getByRole("button", { name: "Reset" }).click();
  await expect(comparison).toHaveCount(0);
});

test("stale responses avoid waiting until stale reads are forbidden", async ({ page }) => {
  await selectScenario(page, "freshness-tradeoff");
  await expect(page.getByLabel("Backend latency")).toHaveValue("800");
  await run(page, "Readers get stale data immediately.");
  const metrics = page.getByRole("region", { name: "Observations" });
  await expect(metrics.getByLabel("Stale responses")).toHaveText("20");
  await expect(metrics.getByLabel("p95")).toHaveText("0 ms");
  await expect(page.getByRole("cell", { name: "stale-return" })).toHaveCount(20);
  const cache = page.getByRole("table", { name: "Current cache state" });
  await expect(cache.getByRole("row", { name: "key-1 fresh cache-set 1800" })).toBeVisible();

  await page.getByLabel("Stale allowed").uncheck();
  await expect(cache).toHaveCount(0);
  await run(page, "Readers wait 800 ms.");
  await expect(metrics.getByLabel("Stale responses")).toHaveText("0");
  await expect(metrics.getByLabel("p95")).toHaveText("800 ms");
  await expect(page.getByRole("cell", { name: "stale-return" })).toHaveCount(0);
  const comparison = page.getByRole("table", { name: "Strategy comparison" });
  await expect(comparison.getByRole("row", { name: "Stale allowed Yes No" })).toBeVisible();
  await expect(comparison.getByRole("row", { name: "p95 0 ms 800 ms" })).toBeVisible();
  await page.getByRole("combobox", { name: "Scenario" }).selectOption("single-writer");
  await expect(comparison).toHaveCount(0);
});

test("reports each key's latest cache event even when histories are partial or out of order", async ({ page }) => {
  await selectScenario(page, "freshness-tradeoff");
  await page.route("**/run", async route => {
    const response = await route.fetch();
    const observation = await response.json();
    observation.events = [
      { time_ms: 900, request_id: 0, key: "key-1", event: "cache-set" },
      { time_ms: 900, request_id: 0, key: "key-4", event: "cache-set" },
      { time_ms: 1000, request_id: 1, key: "key-1", event: "stale-return" },
      { time_ms: 1000, request_id: 2, key: "key-2", event: "cache-miss" },
      { time_ms: 1000, request_id: 3, key: "key-3", event: "cache-hit" },
      { time_ms: 1000, request_id: 4, key: "key-4", event: "cache-miss" },
      { time_ms: 1000, request_id: 5, key: "key-5", event: "cache-hit" },
      { time_ms: 950, request_id: 6, key: "key-5", event: "stale-return" },
      { time_ms: 1010, request_id: 1, key: "key-1", event: "backend-start" },
      { time_ms: 1020, request_id: 2, key: "key-2", event: "lock-wait" },
    ];
    await route.fulfill({ json: observation });
  });
  await run(page, "Hits indicate fresh values and misses leave keys empty.");
  const cache = page.getByRole("table", { name: "Current cache state" });
  await expect(cache.getByRole("row")).toHaveCount(6);
  await expect(cache.getByRole("row", { name: "key-1 stale stale-return 1000" })).toBeVisible();
  await expect(cache.getByRole("row", { name: "key-2 empty cache-miss 1000" })).toBeVisible();
  await expect(cache.getByRole("row", { name: "key-3 fresh cache-hit 1000" })).toBeVisible();
  await expect(cache.getByRole("row", { name: "key-4 empty cache-miss 1000" })).toBeVisible();
  await expect(cache.getByRole("row", { name: "key-5 fresh cache-hit 1000" })).toBeVisible();
});

test("reset cancels a pending run and ignores a late observation", async ({ page }) => {
  await selectScenario(page, "single-writer");
  // Delay delivery after the body has arrived, when abort alone cannot stop it.
  await page.evaluate(() => {
    const fetch = window.fetch;
    window.fetch = async (url, options) => {
      const response = await fetch(url, options);
      window.fetch = fetch;
      const data = await response.json();
      window.pendingSignal = options.signal;
      response.json = () => new Promise(resolve => {
        window.releaseObservation = () => resolve(data);
      });
      return response;
    };
  });
  await run(page, "One writer.");
  await page.waitForFunction(() => Boolean(window.releaseObservation));
  await page.getByRole("button", { name: "Reset" }).click();
  await expect(page.getByLabel("Your prediction")).toHaveValue("");
  expect(await page.evaluate(() => window.pendingSignal.aborted)).toBe(true);
  await page.getByLabel("Lock failure").check();
  await run(page, "All readers bypass the lock.");
  const failed = page.getByRole("cell", { name: "lock-failed" });
  await expect(failed).toHaveCount(40);
  await page.evaluate(async () => {
    window.releaseObservation();
    await new Promise(requestAnimationFrame);
  });
  await expect(failed).toHaveCount(40);
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("rejects invalid workloads and runs the boundary values with scheduled work", async ({ page }) => {
  await selectScenario(page, "expiry-jitter");
  await expect(page.getByRole("button", { name: "Run" })).toBeDisabled();
  for (const [name, invalid, valid] of [
    ["Concurrency", "101", "100"],
    ["TTL (ms)", "99", "100"],
    ["Backend latency", "5001", "5000"],
    ["Hot keys", "1.5", "5"],
  ]) {
    const input = page.getByLabel(name);
    await input.fill(invalid);
    expect(await input.evaluate(field => field.matches(":invalid"))).toBe(true);
    await input.fill(valid);
  }
  await run(page, "Four keys remain fresh.");
  const metrics = page.getByRole("region", { name: "Observations" });
  await expect(metrics.getByLabel("Cache hits")).toHaveText("80");
  await expect(metrics.getByLabel("Cache misses")).toHaveText("20");
  await expect(metrics.getByLabel("Peak backend concurrency")).toHaveText("24");
  await expect(metrics.getByLabel("p50")).toHaveText("0 ms");
  await expect(page.getByRole("cell", { name: "0 (scheduled)" })).toHaveCount(16);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("reports HTTP failures for the catalog and for runs; allows retry", async ({ page }) => {
  await page.route("**/api/scenarios", route => route.fulfill({ status: 503 }));
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("503");
  await page.unroute("**/api/scenarios");
  await selectScenario(page, "lock-failure");
  await expect(page.getByLabel("Lock failure")).toBeChecked();
  await page.route("**/run", route => route.fulfill({ status: 422 }), { times: 1 });
  await run(page, "Failed locks increase backend load.");
  await expect(page.getByRole("alert")).toContainText("422");
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByRole("cell", { name: "lock-failed" })).toHaveCount(12);
  await expect(page.getByRole("alert")).toHaveCount(0);
});
