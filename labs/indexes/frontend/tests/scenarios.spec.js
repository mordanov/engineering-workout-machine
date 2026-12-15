import { expect, test } from "@playwright/test";

const composite = {
  id: "composite-order",
  title: "Composite column order",
  objective: "Use two equality conditions before a date range.",
  prediction: "Which column order will let SQLite search on all three conditions?",
  options: [["region", "status", "created_at"], ["created_at", "region", "status"]],
  counterexample: "Put created_at first. Which conditions leave the search prefix?",
  rewrites: [],
};
const withRewrite = {
  id: "like-function",
  title: "Function on an indexed column",
  objective: "Compare lower(region) with a direct comparison on lowercase data.",
  prediction: "Can SQLite search a plain region index through lower()?",
  options: [["region"]],
  counterexample: "Try the direct comparison with the same index.",
  rewrites: ["direct"],
};

test.beforeEach(async ({ page }) => {
  await page.route("**/api/scenarios", (route) => {
    expect(route.request().method()).toBe("GET");
    return route.fulfill({ json: [withRewrite, composite] });
  });
});

test("runs the selected composite index and compares the plan with a prediction", async ({ page }) => {
  const observation = {
    plan: ["SEARCH orders USING COVERING INDEX learner_index (region=? AND status=? AND created_at>?)"],
    explanation: "Both equality conditions narrow the search before the date range.",
    rows_returned: 74,
    sample_ms: [0.17, 0.15, 0.18, 0.16, 0.14],
  };
  await page.route("**/api/scenarios/composite-order/run", (route) => {
    expect(route.request().method()).toBe("POST");
    expect(route.request().postDataJSON()).toEqual({
      scenario_id: composite.id,
      index: { columns: composite.options[0] },
      rewrite_id: null,
    });
    return route.fulfill({ json: observation });
  });

  await page.goto("/");
  const scenario = page.getByRole("combobox", { name: "Scenario" });
  await expect(scenario).toBeVisible();
  await scenario.selectOption({ label: "Composite column order" });
  await expect(page.getByText(composite.prediction)).toBeVisible();
  await expect(page.getByLabel("Query rewrite")).toHaveCount(0);
  await page.getByRole("radio", { name: "region / status / created_at" }).check();
  const prediction = page.getByRole("textbox", { name: "Your prediction" });
  await prediction.fill("SQLite will use all three columns.");
  await page.getByRole("button", { name: "Run" }).click();

  await expect(page.getByRole("heading", { name: "Query plan" })).toBeFocused();
  await expect(page.locator("pre code")).toHaveText(observation.plan[0]);
  await expect(page.getByRole("heading", { name: "Explanation" })).toBeVisible();
  await expect(page.getByText(observation.explanation)).toBeVisible();
  await expect(page.getByText("Rows returned: 74")).toBeVisible();
  const timings = page.getByRole("table", { name: "Sample timings" });
  await expect(timings.getByRole("cell")).toHaveText(observation.sample_ms.map(String));
  await expect(page.getByText(composite.counterexample)).toBeVisible();
  await expect(page.getByRole("heading", { name: "B-tree access" })).toBeVisible();

  await page.getByRole("button", { name: "Next scenario" }).click();
  await expect(scenario).toHaveValue(withRewrite.id);
  await expect(scenario).toBeFocused();
  await expect(prediction).toBeEmpty();
  await expect(timings).toHaveCount(0);
});

test("a failed rerun removes the previous plan but keeps the prediction", async ({ page }) => {
  const url = "**/api/scenarios/like-function/run";
  await page.route(url, (route) => route.fulfill({
    json: { plan: ["SCAN orders"], explanation: "No index.", rows_returned: 0, sample_ms: [1] },
  }));
  await page.goto("/");
  const prediction = page.getByLabel("Your prediction");
  await prediction.fill("Expect a scan.");
  const run = page.getByRole("button", { name: "Run" });
  await run.click();
  await expect(page.getByText("SCAN orders")).toBeVisible();

  await page.route(url, (route) => route.fulfill({ json: { error: "Run unavailable" } }));
  await run.click();
  await expect(page.getByRole("alert")).toContainText("Run unavailable");
  await expect(page.getByText("SCAN orders")).toHaveCount(0);
  await expect(prediction).toHaveValue("Expect a scan.");
});

test("locks the current run, reports validation errors and resets the rewrite", async ({ page }) => {
  await page.route("**/api/scenarios/like-function/run", async (route) => {
    expect(route.request().postDataJSON()).toEqual({
      scenario_id: withRewrite.id,
      index: null,
      rewrite_id: "direct",
    });
    await expect(page.getByRole("button", { name: /Running/ })).toBeDisabled();
    await route.fulfill({ status: 422, json: { detail: "Unknown rewrite for this scenario" } });
  });
  await page.goto("/");
  const rewrite = page.getByLabel("Query rewrite");
  await expect(rewrite).toBeVisible();
  await rewrite.selectOption("direct");
  await page.getByLabel("Your prediction").fill("Expect a scan without the index.");
  await page.getByRole("button", { name: "Run" }).click();
  await expect(page.getByRole("alert")).toContainText("Unknown rewrite for this scenario");
  await page.getByRole("button", { name: "Reset" }).click();
  await expect(rewrite).toHaveValue("");
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("a delayed run cannot overwrite the next scenario", async ({ page }) => {
  let delayedRun;
  await page.route("**/api/scenarios/like-function/run", (route) => {
    delayedRun = route;
  });
  await page.goto("/");
  const prediction = page.getByLabel("Your prediction");
  await prediction.fill("The function forces a scan.");
  await page.getByRole("button", { name: "Run" }).click();
  await expect.poll(() => delayedRun).toBeDefined();

  const cancelled = page.waitForEvent("requestfailed", (request) => request === delayedRun.request());
  await page.getByRole("button", { name: "Next scenario" }).click();
  await prediction.fill("The date range comes last.");
  await delayedRun.fulfill({
    json: { plan: ["SCAN orders"], explanation: "Old result", rows_returned: 42, sample_ms: [1] },
  });
  await cancelled;

  await expect(page.getByLabel("Scenario", { exact: true })).toHaveValue(composite.id);
  await expect(prediction).toHaveValue("The date range comes last.");
  await expect(page.getByRole("button", { name: "Run" })).toBeEnabled();
  await expect(page.getByRole("heading", { name: "Query plan" })).toHaveCount(0);
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("reports the HTTP status when the catalog is unavailable", async ({ page }) => {
  await page.route("**/api/scenarios", (route) => route.fulfill({ status: 503, body: "Unavailable" }));
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("HTTP 503");
});
