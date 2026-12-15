import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { catalog, freshDemand, alternative, costReduction } from "./fixtures.js";

const fresh = catalog.find(({ id }) => id === "fresh-demand");
const endpoint = "**/api/scenarios/fresh-demand/run";
const prediction = "A stream should improve freshness at the expense of operational complexity.";

async function selectScenario(page, id = fresh.id) {
  await page.route("**/api/scenarios", (route) => route.fulfill({ json: catalog }));
  await page.goto("/");
  const scenario = page.getByRole("combobox", { name: "Scenario" });
  await expect(scenario).toBeVisible();
  await scenario.selectOption(id);
  await expect(page.getByText(catalog.find((item) => item.id === id).objective)).toBeVisible();
  return {
    scenario,
    predictionInput: page.getByRole("textbox", { name: /prediction/i }),
    run: page.getByRole("button", { name: /run scenario/i }),
  };
}

test("each scoring option has one matching ID, concern and label across the catalog", async ({ page }) => {
  // Read the scoring declarations without requiring a running API or Python environment.
  const scoring = readFileSync(new URL("../../backend/app/scoring.py", import.meta.url), "utf8");
  const declarations = /"([^"]+)":\s*OptionEffect\(\s*"([^"]+)",\s*"([^"]+)"/g;
  const expected = [...scoring.matchAll(declarations)].map(([, id, concern, label]) => ({ id, concern, label }));
  expect(expected).toHaveLength(18);
  expect(new Set(expected.map(({ id }) => id)).size).toBe(18);
  for (const { nodes } of [freshDemand, alternative, costReduction]) {
    for (const { id, group, label } of nodes) {
      expect(expected).toContainEqual({ id, concern: group, label });
    }
  }

  const { scenario } = await selectScenario(page);
  const seen = new Set();
  for (const item of catalog) {
    await scenario.selectOption(item.id);
    for (const concern of item.required_concerns) {
      const control = page.getByRole("combobox", { name: new RegExp(concern.replaceAll("_", " "), "i") });
      const options = await control.getByRole("option").evaluateAll((elements) =>
        elements.map(({ value, label }) => ({ id: value, label })),
      );
      const matches = expected.filter((option) => option.concern === concern);
      expect(options).toHaveLength(matches.length);
      for (const { id, label } of matches) expect(options).toContainEqual({ id, label });
      options.forEach(({ id }) => seen.add(id));
    }
  }
  expect(seen.size).toBe(18);
});

test("runs fresh demand and explains the architecture, scores and requirements", async ({ page }) => {
  await page.route(endpoint, (route) => route.fulfill({ json: freshDemand }));
  const { predictionInput, run } = await selectScenario(page);
  await expect(page.getByText(fresh.prediction_question)).toBeVisible();
  await expect(page.getByRole("combobox")).toHaveCount(fresh.required_concerns.length + 1);
  await page.getByLabel("Stream ingestion").selectOption("event-stream");
  await page.getByLabel("Governance").selectOption("catalog-lineage");
  await predictionInput.fill(prediction);
  const request = page.waitForRequest(endpoint);
  await run.click();
  const submitted = await request;
  expect(submitted.method()).toBe("POST");
  expect(submitted.postDataJSON()).toEqual({ scenario_id: fresh.id, choices: fresh.default_choices });

  const diagram = page.getByRole("figure", { name: "Architecture diagram" });
  await expect(diagram).toBeVisible();
  for (const { label } of freshDemand.nodes) {
    await expect(diagram.locator("svg").getByText(label, { exact: true })).toBeVisible();
  }
  await diagram.getByText("Architecture as text").click();
  const groups = diagram.getByRole("list", { name: "Components by concern" });
  for (const { group, label } of freshDemand.nodes) {
    await expect(groups).toContainText(new RegExp(`${group.replaceAll("_", " ")}: ${label}`, "i"));
  }
  await expect(diagram.getByText("Event stream to Raw data lake")).toBeVisible();
  await expect(diagram.getByText("Raw data lake to Catalog and lineage")).toBeVisible();
  const scores = page.getByRole("region", { name: "Scores" });
  await expect(scores).toContainText(/educational.*rule-based/i);
  await expect(scores.getByRole("article")).toHaveCount(5);
  for (const [key, score] of Object.entries(freshDemand.scores)) {
    await expect(scores.getByRole("article", { name: new RegExp(key, "i") })).toContainText(`${score}/100`);
  }
  const table = page.getByRole("table", { name: "Requirements" });
  await expect(table.getByRole("row")).toHaveCount(freshDemand.requirements.length + 1);
  for (const { requirement, status, explanation } of freshDemand.requirements) {
    const row = table.getByRole("row", { name: new RegExp(requirement) });
    await expect(row).toContainText(status);
    await expect(row).toContainText(explanation);
  }
  await expect(page.getByText(freshDemand.tradeoffs[2])).toBeVisible();
  await expect(page.getByText(fresh.counterexample)).toBeVisible();

  await page.getByLabel("Stream ingestion").selectOption("micro-batch");
  await expect(diagram).toHaveCount(0);
  await expect(scores).toHaveCount(0);
  await expect(table).toHaveCount(0);
});

test("diagram keeps standalone and ungrouped nodes legible and available as text", async ({ page }) => {
  const observation = structuredClone(costReduction);
  observation.nodes[0].group = "";
  await page.route("**/api/scenarios/cost-reduction/run", (route) => route.fulfill({ json: observation }));
  const { predictionInput, run } = await selectScenario(page, "cost-reduction");
  await predictionInput.fill("Scheduled forecasts should lower costs.");
  await run.click();
  const diagram = page.getByRole("figure");
  await expect(diagram.locator("svg").getByText("On-demand lake queries")).toBeVisible();
  const sizes = await diagram.locator("svg text").evaluateAll((labels) =>
    labels.map((label) => parseFloat(getComputedStyle(label).fontSize) * label.getScreenCTM().a),
  );
  expect(Math.min(...sizes)).toBeGreaterThanOrEqual(13);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize().width);
  await diagram.getByText("Architecture as text").click();
  const groups = diagram.getByRole("list", { name: "Components by concern" });
  await expect(groups).toContainText("Ungrouped: On-demand lake queries (standalone)");
  await expect(groups).toContainText(/feature serving: Model-local features/i);
  await expect(groups).toContainText(/model serving: Precomputed forecasts/i);
  await expect(diagram.getByText("Model-local features to Precomputed forecasts")).toBeVisible();
});

test("sends edited choices and keeps partial and violated requirements visible", async ({ page }) => {
  await page.route(endpoint, (route) => route.fulfill({ json: alternative }));
  const { predictionInput, run } = await selectScenario(page);
  await predictionInput.fill("Polling may be fresh enough, but we lose history.");
  await page.getByLabel("Stream ingestion").selectOption("micro-batch");
  await page.getByLabel("Raw storage").selectOption("staging-tables");
  await page.getByLabel("Governance").selectOption("local-schemas");
  const request = page.waitForRequest(endpoint);
  await run.click();
  expect((await request).postDataJSON().choices).toEqual(
    alternative.nodes.map(({ group, id }) => ({ concern: group, option: id })),
  );
  await expect(page.getByRole("row", { name: /fresh demand signals/i })).toContainText("partial");
  const historical = page.getByRole("row", { name: /historical inputs/i });
  await expect(historical).toContainText("violated");
  await expect(historical).toContainText("staging-tables lacks retained history.");
});

test("requires a prediction, blocks duplicate runs and allows retry after an error", async ({ page }) => {
  const { predictionInput, run } = await selectScenario(page);
  await predictionInput.fill("  ");
  await expect(run).toBeDisabled();
  await predictionInput.fill(prediction);
  const pending = new Promise((resolve) => page.route(endpoint, resolve, { times: 1 }));
  await run.click();
  const route = await pending;
  await expect(page.getByRole("status")).toContainText(/running/i);
  await expect(run).toBeDisabled();
  await route.fulfill({ status: 422, json: { detail: "Missing required concerns" } });
  await expect(page.getByRole("alert")).toContainText("Missing required concerns");
  await expect(run).toBeEnabled();
  await page.route(endpoint, (route) => route.fulfill({ json: freshDemand }));
  await run.click();
  await expect(page.getByRole("figure")).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("switching scenarios aborts a pending run and resets the prediction and controls", async ({ page }) => {
  const { scenario, predictionInput, run } = await selectScenario(page);
  const pending = new Promise((resolve) => page.route(endpoint, resolve));
  await predictionInput.fill(prediction);
  await run.click();
  const route = await pending;
  const aborted = page.waitForEvent("requestfailed", (request) => request === route.request());
  await scenario.selectOption("lean-serving");
  await route.fulfill({ json: freshDemand });
  await aborted;
  await expect(predictionInput).toHaveValue("");
  await expect(page.getByRole("combobox")).toHaveCount(3);
  await expect(page.getByLabel("Feature serving")).toHaveValue("embedded-features");
  await expect(page.getByRole("figure")).toHaveCount(0);
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(run).toBeDisabled();
});

test("editing a pending run protects newer choices and results even if the old response arrives", async ({ page }) => {
  // Simulate a transport that completes despite the abort, exercising the stale-result guard.
  await page.addInitScript(() => {
    const fetch = window.fetch;
    window.fetch = (url, options) => fetch(url, { ...options, signal: undefined });
  });
  const { predictionInput, run } = await selectScenario(page);
  const pending = new Promise((resolve) => page.route(endpoint, resolve, { times: 1 }));
  await predictionInput.fill(prediction);
  await run.click();
  const old = await pending;
  await expect(run).toBeDisabled();
  await page.getByLabel("Stream ingestion").selectOption("micro-batch");
  await expect(run).toBeEnabled();
  await page.getByLabel("Raw storage").selectOption("staging-tables");
  await page.getByLabel("Governance").selectOption("local-schemas");
  await predictionInput.fill("Polling might be sufficient.");
  await page.route(endpoint, (route) => route.fulfill({ json: alternative }));
  await run.click();
  const row = page.getByRole("row", { name: /fresh demand signals/i });
  await expect(row).toContainText("partial");

  const late = page.waitForResponse((response) => response.request() === old.request());
  await old.fulfill({ json: freshDemand });
  await (await late).finished();
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  await expect(row).toContainText("partial");
  await expect(page.getByLabel("Stream ingestion")).toHaveValue("micro-batch");
  await expect(predictionInput).toHaveValue("Polling might be sufficient.");
  await expect(page.getByRole("figure")).not.toContainText("Event stream");
});
