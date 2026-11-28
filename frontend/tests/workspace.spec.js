import { test, expect } from "@playwright/test";
import path from "node:path";

async function login(page, name = "Staff") {
  await page.goto("/");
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
    .getByText("Fictional approved multi-region migration", { exact: true })
    .click();
  await expect(
    page.locator(".source-excerpt").filter({ hasText: "CockroachDB approved" }),
  ).toBeVisible();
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
  await page.getByRole("button", { name: /Test your access/ }).click();
  await page
    .getByRole("button", { name: "Ask Lore", exact: true })
    .last()
    .click();
  await expect(page.locator(".answer-text")).toContainText(
    "123456 demo credits",
  );
  await page.getByRole("button", { name: "Sign out and switch role" }).click();
  await page.getByRole("button", { name: /^External Test access/ }).click();
  await page.getByRole("button", { name: "Open workspace" }).click();
  await expect(page.locator("body")).not.toContainText("123456");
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
  await page.getByRole("button", { name: "Decisions", exact: true }).click();
  await page
    .getByRole("button", { name: /CockroachDB database selection/ })
    .click();
  await expect(page.locator(".decision-detail")).toContainText("DEMO-D2");
  await expect(page.locator(".decision-detail .timeline")).toContainText(
    "PostgreSQL",
  );
  await page.getByRole("button", { name: "Knowledge graph" }).click();
  await page.getByRole("button", { name: "Load graph" }).click();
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
    page.getByRole("button", { name: "Data & ownership" }),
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
  await page.getByRole("button", { name: "Data & ownership" }).click();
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
    page.getByRole("heading", { name: "Find the context." }),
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
