import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import { CHART, newChart, saveChart, uniqueName, waitForPreview } from "../e2e/helpers";

/** Two Python interpreters have to start before the editor appears. */
async function openSite(page: Page): Promise<void> {
  await page.goto("/#/editor");
  await expect(page.getByTestId("app")).toBeVisible({ timeout: 120_000 });
}

test("write, save, reload and export a chart with no server", async ({ page, context }) => {
  // A build with a Google client id preloads these; nothing else may leave the site.
  const google = /^https:\/\/(accounts|apis)\.google\.com\//;
  await context.route(google, (route) => route.fulfill({ contentType: "text/javascript", body: "" }));
  const problems: string[] = [];
  context.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  context.on("weberror", (error) => problems.push(String(error.error())));
  const requests: string[] = [];
  context.on("request", (request) => requests.push(request.url()));

  await openSite(page);
  const name = uniqueName("site");
  await newChart(page, CHART, name);
  await waitForPreview(page);
  await saveChart(page);

  await page.reload();
  await openSite(page);
  await page.getByTestId(`file-${name}`).click();
  await expect(page.locator(".cm-content")).toContainText("E2E Song");
  await waitForPreview(page);

  await page.getByTestId("export-menu").click();
  const downloading = page.waitForEvent("download");
  await page.getByRole("menuitem", { name: "PDF" }).click();
  const pdf = fs.readFileSync(await (await downloading).path());
  expect(pdf.subarray(0, 4).toString()).toBe("%PDF");

  const second = await context.newPage();
  await second.goto("/");
  await expect(second.getByText("chordc is already open in another tab")).toBeVisible();

  // Everything is self-hosted, no /api call leaves the page, and the CSP blocks nothing.
  const foreign = requests.filter((url) => /^https?:/.test(url) && !google.test(url) && !url.startsWith("http://127.0.0.1:8098/"));
  expect(foreign).toEqual([]);
  expect(requests.filter((url) => new URL(url).pathname.startsWith("/api/"))).toEqual([]);
  expect(problems).toEqual([]);
});
