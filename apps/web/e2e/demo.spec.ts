/**
 * End-to-end journey on the LIVE app (synthetic demo tenant):
 * login -> data upload (mapping wizard + DQ report) -> dashboard -> copilot question -> approve an action (audited).
 * Also captures full-page screenshots of every page for the report (docs/report/screenshots/).
 */
import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

const SHOTS = path.resolve(__dirname, "../../../docs/report/screenshots");
const PASSWORD = "Demo@2026!";

async function login(page: Page, email: string) {
  await page.goto("/login");
  await page.fill("#email", email);
  await page.fill("#password", PASSWORD);
  await page.click("button[type=submit]");
  await page.waitForURL("**/dashboard", { timeout: 90_000 });
}

async function shot(page: Page, name: string) {
  await page.waitForLoadState("networkidle").catch(() => undefined);
  await page.waitForTimeout(1200);
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });
}

test("analyst uploads messy data and sees the data-quality report", async ({ page }) => {
  await login(page, "analyst_admin@demo.aiops-demo.com");
  await page.goto("/data");
  await page.setInputFiles("#upfile", path.resolve(__dirname, "../public/samples/messy_products.csv"));
  await page.getByRole("button", { name: /preview/i }).click();
  await expect(page.getByText("2. Confirm the column mapping")).toBeVisible();
  await shot(page, "05_data_mapping_wizard");
  await page.getByRole("button", { name: /validate and load/i }).click();
  await expect(page.getByText("Data-quality report")).toBeVisible();
  await shot(page, "06_data_quality_report");
});

test("owner journey: dashboard -> copilot -> approve action (audited)", async ({ page }) => {
  await page.goto("/login");
  await shot(page, "00_login");
  await login(page, "owner@demo.aiops-demo.com");
  await expect(page.getByRole("heading", { name: "Operations dashboard" })).toBeVisible();
  await expect(page.getByText("Revenue (30 days)")).toBeVisible();
  await shot(page, "01_dashboard");

  await page.goto("/copilot");
  await page.fill("#q", "Which customers are driving the revenue decline in the last 90 days?");
  await page.getByRole("button", { name: /^ask$/i }).click();
  await expect(page.getByText(/T1/).first()).toBeVisible({ timeout: 90_000 });
  await page.getByRole("button", { name: /show tool trace/i }).first().click();
  await shot(page, "02_copilot_answer_trace");

  await page.goto("/actions");
  await expect(page.getByRole("heading", { name: "Action Center" })).toBeVisible();
  await shot(page, "03_action_center");
  const card = page.locator("article").filter({ has: page.getByRole("button", { name: "Approve" }) }).first();
  const title = (await card.locator("h2").textContent()) ?? "";
  await card.locator("input").fill("E2E test: approved by demo owner");
  await card.getByRole("button", { name: "Approve" }).click();
  await page.getByRole("button", { name: "Approved" }).click();
  await expect(page.getByText(title.slice(0, 40)).first()).toBeVisible();

  await page.goto("/admin");
  await expect(page.getByText("action.approve").first()).toBeVisible();
  await shot(page, "04_audit_log");
});

test("evidence screenshots of every module page", async ({ page }) => {
  await login(page, "owner@demo.aiops-demo.com");
  const pages: [string, string, (() => Promise<void>)?][] = [
    ["/forecast", "07_forecast"],
    ["/inventory", "08_inventory", async () => page.locator("tbody tr").first().click()],
    ["/customers", "09_customers", async () => page.locator("tbody tr").first().click()],
    ["/suppliers", "10_suppliers", async () => page.locator("tbody tr").first().click()],
    ["/anomalies", "11_anomalies"],
    ["/documents", "12_documents"],
    ["/models", "13_models"],
  ];
  for (const [url, name, act] of pages) {
    await page.goto(url);
    await page.waitForLoadState("networkidle").catch(() => undefined);
    if (act) {
      await act();
      await page.waitForTimeout(2500);
    }
    await shot(page, name);
  }
});

test("role-based views and tenant isolation in the UI", async ({ page }) => {
  await login(page, "sales_manager@demo.aiops-demo.com");
  await expect(page.getByRole("link", { name: "Customers" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Inventory" })).toHaveCount(0);
  await shot(page, "14_sales_manager_view");
  await page.getByRole("button", { name: "Sign out" }).click();
  await login(page, "owner@second.aiops-demo.com");
  await expect(page.getByText(/Northwind Packaging/).first()).toBeVisible();
  await shot(page, "15_second_tenant_dashboard");
});
