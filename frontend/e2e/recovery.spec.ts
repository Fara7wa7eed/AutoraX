import { expect, test } from "@playwright/test";

test("assigned reviewer approves a sandbox recovery and sees one reconciled receipt", async ({ page, request }) => {
  const headers = { "X-Admin-Token": "browser-test-only" };
  let token = "";
  expect((await request.post("/v1/pipeline/run-batch?cursor=recovery-demo&size=40", { headers })).ok()).toBeTruthy();
  const queue = await (await request.get("/v1/risk-queue?tier=HIGH&limit=20")).json();
  let shipment;
  for (const item of queue.items) {
    const sample = await (await request.get("/v1/events/" + encodeURIComponent(item.event_id))).json();
    if (!sample.recommendations.length) continue;
    const role = sample.recommendations[0].payload.recommended_actions[0].approver_role;
    const enrollment = await request.post("/v1/recovery/reviewers", { headers,
      data: { reviewer_id: "demo-planner", region: "*", role } });
    expect(enrollment.status()).toBe(201);
    token = (await enrollment.json()).token;
    const response = await request.post("/v1/shipments/analyze", { data: {
      shipment_reference: "DEMO-" + sample.event.source_record_id, order_datetime: sample.event.event_time || sample.event.created_at || "2026-12-01T09:00:00Z",
      features: sample.event.features } });
    expect(response.ok(), await response.text()).toBeTruthy();
    shipment = await response.json();
    break;
  }
  expect(shipment?.recommendation_id).toBeTruthy();
  const href = "/events/" + encodeURIComponent(shipment.event_id);
  await page.goto("/actions");
  const row = page.locator(".action-item", { has: page.locator('a[href="' + href + '"]') });
  await row.getByLabel("Reviewer credential").fill(token);
  await row.getByRole("button", { name: "Approve recommendation" }).click();
  await expect(page.getByRole("status")).toContainText("sandbox fulfillment request is queued");
  const url = "/v1/recovery/cases/" + shipment.recommendation_id;
  const detail = await (await request.get(url)).json();
  const adapter = "/v1/recovery/handoffs/" + detail.handoff.intervention_id;
  const ack = await request.post(adapter + "/sandbox-ack", { headers });
  expect(ack.ok()).toBeTruthy();
  expect(await (await request.post(adapter + "/sandbox-ack", { headers })).json()).toEqual(await ack.json());
  expect((await request.post(adapter + "/sandbox-outcome", { headers, data: { result: "successful", evidence: "Competition sandbox delivery receipt" } })).ok()).toBeTruthy();
  await page.goto(href);
  const timeline = page.locator("section").filter({ has: page.getByRole("heading", { name: "Recovery timeline" }) });
  await expect(timeline).toContainText("Simulated outcome: successful");
  await expect(timeline.getByText(/sandbox acknowledged/)).toHaveCount(1);
  if (process.env.AUTORAX_RECOVERY_SCREENSHOT) {
    await timeline.screenshot({ path: process.env.AUTORAX_RECOVERY_SCREENSHOT });
  }
});

test("administrator changes reviewer availability without exposing credentials", async ({ page, request }) => {
  const admin = { "X-Admin-Token": "browser-test-only" };
  const created = await request.post("/v1/recovery/reviewers",{headers:admin,data:{reviewer_id:"coverage-test",region:"Africa",role:"manager"}});
  expect(created.status()).toBe(201);
  await page.goto("/administration");
  await page.getByLabel("Administrator credential").fill("browser-test-only");
  await page.getByRole("button",{name:"Open administration"}).click();
  const row=page.getByRole("row").filter({hasText:"coverage-test"});
  await row.getByRole("button",{name:"Change availability"}).click();
  await page.getByRole("button",{name:"Confirm change"}).click();
  await expect(row.getByText("Unavailable",{exact:true})).toBeVisible();
  await page.getByRole("button",{name:"Lock",exact:true}).click();
  await expect(page.getByLabel("Administrator credential")).toHaveValue("");
});
