import { expect, test } from "@playwright/test";

test("open an automatically assessed order and approve its recommendation", async ({ page, request }) => {
  const batch = await request.post("/v1/pipeline/run-batch?cursor=incoming_orders&size=40", { headers: { "X-Admin-Token": "browser-test-only" } });
  expect(batch.ok()).toBeTruthy();
  await page.goto("/");
  await expect(page.getByText("CSV test orders and Digital Twin simulations are separate", { exact: false })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Operations overview" })).toBeVisible();
  await expect(page.getByText("Delivery outcomes recorded", { exact: true })).toBeVisible();
  await expect(page.getByRole("img", { name: /HIGH orders closed/ })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Open the HIGH-tier queue →" })).toBeVisible();

  await page.getByRole("link", { name: "Risk Queue", exact: true }).click();
  await page.getByRole("group", { name: "delivery risk" }).getByRole("button", { name: "High" }).click();
  const firstRow = page.locator("tbody tr").first();
  const first = firstRow.getByRole("link");
  await expect(first).toBeVisible();
  await expect(first).not.toHaveText(/^Order row:/);
  const href = (await first.getAttribute("href"))!;
  const eventId = decodeURIComponent(href.replace(/^\/events\//, ""));
  await first.click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Delivery risk", exact: true })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: /Recommended actions/ })).toBeVisible();
  await expect(page.locator(".rec")).not.toContainText(/delivery-risk rating|late_delivery_v1/);
  await expect(page.locator('[aria-label="Activity timeline"] time').first()).toHaveAttribute("datetime", /Z$/);
  await expect(page.locator(".score")).toHaveCount(0); // keep the internal benchmark score out of the order view

  const detail = await request.get(`/v1/events/${encodeURIComponent(eventId)}`);
  expect(detail.ok()).toBeTruthy();
  const historical = (await detail.json()).event.data_class === "real_historical_benchmark";
  const recordOutcome = page.getByRole("button", { name: "Record outcome from test label" });
  if (historical) {
    await recordOutcome.click();
    await expect(page.getByText("not a real delivery result")).toBeVisible();
  } else {
    await expect(recordOutcome).toHaveCount(0);
  }

  await page.getByRole("link", { name: "Review recommendation →" }).click();
  const item = page.locator(".action-item", { has: page.locator(`a[href="/events/${encodeURIComponent(eventId)}"]`) });
  await item.getByLabel("Reviewer").fill("E2E planner");
  await item.getByRole("button", { name: "Approve recommendation" }).click();
  await expect(page.getByRole("status")).toContainText("Approval saved");
  const detailLink = `/events/${encodeURIComponent(eventId)}`;
  await page.getByRole("button", { name: "approved" }).click();
  const approved = page.locator(".action-item", { has: page.locator(`a[href="${detailLink}"]`) });
  await expect(approved).toBeVisible();
  await approved.locator(`a[href="${detailLink}"]`).click();
  await expect(page.getByRole("region", { name: "After approval" })).toContainText(
    historical ? "Delivery result saved" : "Delivery result still open");
});

test("medium- and low-risk orders show guidance without approval controls", async ({ page, request }) => {
  const batch = await request.post("/v1/pipeline/run-batch?cursor=guidance-test&size=40", { headers: { "X-Admin-Token": "browser-test-only" } });
  expect(batch.ok()).toBeTruthy();

  for (const [tier, guidance] of [
    ["MEDIUM", "Confirm that the current shipping method can meet the planned shipping window."],
    ["LOW", "Continue with normal processing."],
  ]) {
    const queue = await request.get(`/v1/risk-queue?tier=${tier}&limit=1`);
    expect(queue.ok()).toBeTruthy();
    const { items } = await queue.json();
    expect(items).toHaveLength(1);
    await page.goto(`/events/${encodeURIComponent(items[0].event_id)}`);
    await expect(page.getByRole("heading", { name: "Recommended next steps" })).toBeVisible();
    await expect(page.getByText(guidance, { exact: false })).toBeVisible();
    await expect(page.getByRole("button", { name: "Generate recommendation" })).toHaveCount(0);
  }
});

test("Orders links to live CSV progress instead of showing a manual intake form", async ({ page }) => {
  await page.goto("/queue");
  await expect(page.getByText("Add a user-entered order")).toHaveCount(0);
  await page.getByRole("main").getByRole("link", { name: "Automation", exact: true }).click();
  await expect(page.getByRole("progressbar", { name: "CSV orders processed" })).toBeVisible();
  await page.getByLabel("Run status").selectOption("failed");
  await expect(page.getByText("No matching runs")).toBeVisible();
});

test("Knowledge displays sources from the Python assistant", async ({ page }) => {
  await page.route("**/v1/knowledge/chat", async (route) => {
    expect(route.request().postDataJSON()).toEqual({ message: "Who approves a shipping upgrade?" });
    await route.fulfill({ json: { answer: "A supervisor approves the upgrade. Source: Late-Delivery Policy, S6.", citations: [{ chunk_id: "fixture-1", document_name: "Late-Delivery Policy", document_version: "1" }] } });
  });
  await page.goto("/knowledge");
  await page.getByLabel("Your question").fill("Who approves a shipping upgrade?");
  await page.getByRole("button", { name: "Ask" }).click();
  await expect(page.getByText(/A supervisor approves.*S6/)).toBeVisible();
  await expect(page.getByRole("list", { name: "Sources" })).toContainText("Late-Delivery Policy");
  await expect(page.getByText("Document library")).toHaveCount(0);
});

test("scenario page compares strategies, labelled simulation", async ({ page }) => {
  await page.goto("/scenarios");
  await expect(page.getByText("Compare recovery options")).toBeVisible();
  const scenario = page.locator(".scen-list button.scen").first();
  await scenario.click();
  await expect(page.getByTestId("best-strategy")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Send top result for review" }).click();
  await expect(page.getByText("Evidence-based review prepared")).toBeVisible({ timeout: 15_000 });
  await page.getByText("Why this strategy?", { exact: true }).first().click();
  await expect(page.getByText(/Retrieved policy evidence:/)).toBeVisible({ timeout: 15_000 });
  await expect(page.locator("details[open]").getByText(/uncertainty interval is unavailable/i)).toBeVisible();
  await page.getByRole("button", { name: "Save for planning", exact: true }).first().click();
  await expect(page.getByRole("status")).toContainText("Saved for planning");
  await page.reload();
  await expect(page.getByText(/Saved:/).first()).toBeVisible();
  await scenario.click();
  await expect(page.getByRole("button", { name: "Saved", exact: true }).first()).toBeVisible();
  await expect(page.getByText("Saved for planning")).toBeVisible();
});

test("health page and deep links", async ({ page, request }) => {
  expect((await request.get("/assets/missing-build.js")).status()).toBe(404);
  expect((await request.get("/v1/unknown-route")).status()).toBe(404);
  await page.goto("/model-health");
  await expect(page.getByRole("heading", { name: "Performance report" })).toBeVisible();
  await page.goto("/workflows");
  await expect(page.getByRole("heading", { name: "Automation impact" })).toBeVisible();
});
