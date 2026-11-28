import { test, expect } from "@playwright/test";
import path from "node:path";

async function login(page, name = "Staff") {
  await page.goto(name === "Agent" ? "/#decision-context" : "/#workbook");
  if (!["Staff", "Admin"].includes(name))
    await page.getByText("Test another access role", { exact: true }).click();
  await page.getByRole("button", { name: new RegExp(`^${name} `) }).click();
  await page.getByRole("button", { name: "Open workspace" }).click();
  await expect(
    page.getByRole("navigation", { name: "Main navigation" }),
  ).toBeVisible();
}

test("current and historical answers come from real evidence", async ({
  page,
}) => {
  await login(page);
  await page
    .getByRole("button", { name: "Ask Lore", exact: true })
    .last()
    .click();
  await expect(page.locator(".answer-text")).toContainText("CockroachDB");
  await expect(page.locator(".answer-text")).toContainText(
    "Multi-region requirements",
  );
  await page
    .getByRole("button", { name: "Read the evidence", exact: true })
    .click();
  await page
    .getByText("Fictional approved multi-region migration", { exact: true })
    .click();
  await expect(
    page.locator(".source-excerpt").filter({ hasText: "CockroachDB approved" }),
  ).toBeVisible();
  await page.getByText("Try an example question", { exact: true }).click();
  await page.getByRole("button", { name: /A moment in the past/ }).click();
  await page
    .getByRole("button", { name: "Ask Lore", exact: true })
    .last()
    .click();
  await expect(page.locator(".answer-text")).toContainText("PostgreSQL");
  await expect(page.locator(".answer-text")).not.toContainText("CockroachDB");
});

test("switching roles clears old evidence and enforces external access", async ({
  page,
}) => {
  await login(page, "Manager");
  await page.getByText("Try an example question", { exact: true }).click();
  await page.getByRole("button", { name: /Test your access/ }).click();
  await page
    .getByRole("button", { name: "Ask Lore", exact: true })
    .last()
    .click();
  await expect(page.locator(".answer-text")).toContainText(
    "123456 demo credits",
  );
  await page.getByRole("button", { name: "Sign out and switch role" }).click();
  await page.getByText("Test another access role", { exact: true }).click();
  await page.getByRole("button", { name: /^External Test access/ }).click();
  await page.getByRole("button", { name: "Open workspace" }).click();
  await expect(page.locator("body")).not.toContainText("123456");
  await page.goto("/#workbook");
  await page
    .getByRole("button", { name: "Ask Lore", exact: true })
    .last()
    .click();
  await expect(page.locator(".results .status").first()).toHaveText(
    /access denied/i,
  );
  await expect(page.locator("body")).not.toContainText("123456");
  await expect(page.locator(".evidence-card")).toHaveCount(0);
});

test("decision detail and graph can be inspected", async ({ page }) => {
  await login(page);
  await page.locator(".tools-menu summary").click();
  await page
    .getByRole("button", { name: "Explore evidence", exact: true })
    .click();
  await page
    .getByRole("button", { name: /CockroachDB database selection/ })
    .click();
  await expect(page.locator(".decision-detail")).toContainText("DEMO-D2");
  await expect(page.locator(".decision-detail .timeline")).toContainText(
    "PostgreSQL",
  );
  await page
    .getByRole("button", { name: "Knowledge graph", exact: true })
    .click();
  await expect(
    page.getByRole("combobox", { name: "Project", exact: true }),
  ).toHaveCount(0);
  await expect(page).toHaveURL(/#graph$/);
  await page.locator(".tools-menu summary").click();
  await page
    .getByRole("button", { name: "Project graph", exact: true })
    .click();
  await expect(page.getByLabel("Authorized knowledge graph")).toBeVisible();
  await expect(page.locator(".graph-node")).not.toHaveCount(0);
  await expect(page.locator(".graph-panel")).not.toContainText("123456");
  await page.locator(".graph-node").first().click();
  await expect(
    page.getByRole("button", { name: "Explore neighbors" }),
  ).toBeVisible();
});

test("agent packet preserves approved constraints", async ({ page }) => {
  await login(page, "Agent");
  await page.getByRole("button", { name: "Retrieve context" }).click();
  await expect(page.locator(".results")).toContainText("CockroachDB");
  await expect(page.locator(".constraint-panel").first()).toContainText(
    "Maintain multi-region replication",
  );
  await expect(
    page.getByRole("button", { name: "Import records", exact: true }),
  ).toHaveCount(0);
  await page.getByText("Inspect API response", { exact: true }).click();
  await expect(page.locator("pre")).toContainText(
    '"content_is_untrusted": true',
  );
  await expect(page.locator("pre")).not.toContainText("123456");
});

test("administrator can re-import the workbook without duplicating records", async ({
  page,
}) => {
  await login(page, "Admin");
  await page.getByRole("button", { name: "Manage data", exact: true }).click();
  await page
    .getByRole("button", { name: "Import records", exact: true })
    .click();
  await page
    .getByLabel("Participant workbook")
    .setInputFiles(
      path.resolve("../backend/datasets/PS01_Missing_Context.xlsx"),
    );
  await page
    .getByRole("button", { name: "Import workbook", exact: true })
    .click();
  await expect(page.locator(".import-result")).toContainText("completed");
  await expect(
    page.locator(".import-counts").getByText("670", { exact: true }),
  ).toBeVisible();
  await expect(
    page.locator(".import-counts").getByText("inserted"),
  ).toBeVisible();
});

test("small screens remain usable and sessions survive reload", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page);
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Ask about the workbook" }),
  ).toBeVisible();
  const width = await page.evaluate(() => ({
    body: document.documentElement.scrollWidth,
    viewport: innerWidth,
  }));
  expect(width.body).toBeLessThanOrEqual(width.viewport);
  await page
    .getByRole("button", { name: "Ask Lore", exact: true })
    .last()
    .click();
  await expect(page.locator(".answer-text")).toContainText("CockroachDB");
});

test("graph supports search, focus, zoom, dragging and motion controls", async ({
  page,
}) => {
  await login(page);
  await page.locator(".tools-menu summary").click();
  await page
    .getByRole("button", { name: "Project graph", exact: true })
    .click();
  await expect(page.locator(".explorer-node").first()).toBeVisible();
  const initialZoom = await page.getByLabel("Graph zoom").innerText();
  await page.getByRole("button", { name: "Zoom in", exact: true }).click();
  await expect(page.getByLabel("Graph zoom")).not.toHaveText(initialZoom);
  await page.getByRole("button", { name: "Fit view", exact: true }).click();
  await page
    .getByRole("button", { name: "Pause animation", exact: true })
    .click();
  await expect(page.locator(".flowing")).toHaveCount(0);
  await page
    .getByRole("button", { name: "Animate connections", exact: true })
    .click();
  await expect(page.locator(".flowing").first()).toBeVisible();
  await page.getByLabel("Find a graph node").fill("DEMO-D2");
  await page
    .locator(".graph-search-results button")
    .filter({ hasText: "Fictional approved" })
    .click();
  await expect(page.getByLabel("Selected node details")).toContainText(
    "not a live Google Docs connection",
  );
  const focused = await page.locator(".graph-node").count();
  await page.getByLabel("Focus connections").uncheck();
  expect(await page.locator(".graph-node").count()).toBeGreaterThan(focused);
  const node = page.locator(".graph-node.selected");
  await node.scrollIntoViewIfNeeded();
  const before = await node.getAttribute("transform");
  const box = await node.boundingBox();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(
    box.x + box.width / 2 + 35,
    box.y + box.height / 2 + 20,
    { steps: 5 },
  );
  await page.mouse.up();
  expect(await node.getAttribute("transform")).not.toBe(before);
  await page.screenshot({
    path: "test-results/graph-explorer.png",
    fullPage: true,
  });
});

test("data guide explains workbook and connector imports", async ({ page }) => {
  await login(page);
  await page.getByRole("button", { name: "Manage data", exact: true }).click();
  await page
    .getByRole("button", { name: "How data gets here", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "How records get into Lore" }),
  ).toBeVisible();
  await expect(page.locator(".data-guide")).toContainText(
    "import recent Slack messages",
  );
  await expect(page.locator(".data-guide")).toContainText(
    "No Google Docs account is connected",
  );
  await expect(page.locator(".data-guide")).toContainText(
    "does not record, transcribe, or join meetings",
  );
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});

test("navigation guides a user from question to evidence and sources", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await login(page);
  await expect(
    page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("button"),
  ).toHaveCount(5);
  await expect(page.getByLabel("As of")).not.toBeVisible();
  await page.screenshot({ path: "test-results/simple-home.png" });
  await page.getByRole("button", { name: "Ask Lore", exact: true }).click();
  await expect(page.locator(".answer-text")).toContainText("CockroachDB");
  await expect(page.locator(".timeline")).not.toBeVisible();
  await page
    .getByRole("button", { name: "Read the evidence", exact: true })
    .click();
  await expect(page.locator(".evidence-card").first()).toBeVisible();
  await page
    .getByRole("button", { name: "View current project graph", exact: true })
    .click();
  await expect(page.getByLabel("Authorized knowledge graph")).toBeVisible();
  await expect(page).toHaveURL(/#project-graph$/);
  await page.goBack();
  await expect(page.locator(".evidence-card").first()).toBeVisible();
  await page.getByRole("button", { name: "Manage data", exact: true }).click();
  await expect(
    page.locator(".source-row").filter({ hasText: "Slack" }),
  ).toContainText("On-demand import");
  await expect(
    page.getByRole("button", { name: "Import a workbook", exact: true }),
  ).toHaveCount(0);
  await page.screenshot({ path: "test-results/simple-data.png" });
  await page
    .getByRole("button", { name: "Ask about these records", exact: true })
    .click();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: "test-results/simple-mobile.png" });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});
