import { expect, test } from "@playwright/test";

test.skip(process.env.AUTORAX_MODE !== "competition_demo" && !process.env.AUTORAX_DEMO_URL,
  "Run against the competition demo.");

test("competition portals open directly, reload and show scoped data", async ({ page }) => {
  test.setTimeout(180_000);
  const verify = expect.configure({ timeout: 20_000 });
  const failures: string[] = [];
  page.on("pageerror", error => failures.push(error.message));
  page.on("response", response => {
    if (response.status() >= 400 && new URL(response.url()).pathname.startsWith("/v1/")) {
      failures.push(response.status() + " " + response.url());
    }
  });

  await page.goto("/");
  await page.getByRole("link", { name: "Open Operator Control Tower" }).click();
  await verify(page.getByRole("heading", { name: "Operations overview" })).toBeVisible();

  for (const [path, title] of [
    ["operator", "Operations overview"], ["orders", "All Orders"], ["priority", "Priority Center"],
    ["supply-chain", "Supply Chain"], ["actions", "Recommendations and decisions"], ["copilot", "AI Copilot"],
    ["scenarios", /^(Digital Twin|Strategies)/], ["incidents", "Incident Center"], ["workflows", "Automation impact"],
    ["communications", "Communications"], ["knowledge", "Knowledge assistant"],
    ["model-health", "Performance report"], ["administration", "Administration"],
  ]) {
    await page.goto("/" + path);
    await verify(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
    await page.reload();
    await verify(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
    await verify(page.locator('input[type="password"]'), String(title)).toHaveCount(0);
  }

  await page.goto("/scenarios");
  await page.getByRole("button", { name: /Compare .* recovery options/ }).first().click();
  await page.getByRole("button", { name: "Save for planning" }).first().click();
  await verify(page.getByText("Saved for planning:", { exact: false })).toBeVisible();

  await page.goto("/orders");
  await verify(page.getByText("DEMO-001").first()).toBeVisible();
  await page.getByRole("button", { name: /Overdue commitments/ }).click();
  await verify(page.getByText("DEMO-001").first()).toBeVisible();
  await verify(page.getByText("DEMO-002")).toHaveCount(0);

  await page.goto("/");
  await page.getByRole("link", { name: "Open Customer Portal" }).click();
  for (const [view, title] of [
    ["dashboard", "My Dashboard"], ["orders", "My Orders"], ["track", "Track Delivery"],
    ["notifications", "Notifications"], ["ask", "Ask AutoraX"], ["history", "Order History"],
    ["support", "Customer Support"], ["account", "My Account"],
  ]) {
    await page.goto("/track?view=" + view);
    await page.reload();
    await verify(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
    await verify(page.getByRole("navigation", { name: "Customer navigation" }), title).toBeVisible({ timeout: 20_000 });
    await verify(page.locator('input[type="password"]'), String(title)).toHaveCount(0);
  }
  await page.goto("/track");
  await verify(page.getByText("DEMO-001", { exact: true }).first()).toBeVisible();
  await verify(page.getByText("DEMO-004", { exact: true })).toHaveCount(0);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "العربية" }).click();
  await verify(page.locator(".customer-shell")).toHaveAttribute("dir", "rtl");
  expect(failures).toEqual([]);
});
