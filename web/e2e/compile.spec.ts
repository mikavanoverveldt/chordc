import {
  expect,
  newChart,
  openEditor,
  replaceSource,
  test,
  waitForPreview,
} from "./helpers";

test.describe("compile feedback", () => {
  test("previews the compile response without a second PDF export", async ({ page }) => {
    const exports: string[] = [];
    page.on("request", (request) => {
      if (new URL(request.url()).pathname === "/api/export") exports.push(request.url());
    });
    await openEditor(page);
    await newChart(page, "C G Am F\n");
    await waitForPreview(page);
    expect(exports).toEqual([]);
  });

  test("warnings surface in the status bar", async ({ page }) => {
    await openEditor(page);
    await newChart(page, "Cx G\nC G\n");
    await waitForPreview(page);

    await expect(page.getByTestId("statusbar")).toContainText("0 errors, 1 warning");
  });

  test("a failed compile keeps the last good preview and says it is stale", async ({ page }) => {
    await openEditor(page);
    await newChart(page, "C G Am F\n");
    await waitForPreview(page);

    await page.route("**/api/compile", async (route) => {
      if (route.request().method() === "POST") {
        await route.fulfill({
          status: 500,
          contentType: "application/json",
          body: JSON.stringify({ ok: false, error: "simulated compiler outage" }),
        });
      } else {
        await route.continue();
      }
    });

    await replaceSource(page, "C F G\n");
    await expect(page.getByText("Preview is stale", { exact: true })).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.locator(".preview-canvas")).toBeVisible();
    await expect(page.locator(".statusbar")).toContainText("Preview is stale");
    await expect(page.locator(".preview-banner")).toContainText("simulated compiler outage");

    await page.unroute("**/api/compile");
    await replaceSource(page, "C F G Am\n");
    await expect(page.getByText("Preview is stale", { exact: true })).toHaveCount(0, {
      timeout: 15_000,
    });
  });
});
