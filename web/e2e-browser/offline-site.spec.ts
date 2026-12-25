import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import { CHART, newChart, saveChart, uniqueName, waitForPreview } from "../e2e/helpers";

const built = new URL("../../dist/browser/sw.js", import.meta.url);

const appShows = (page: Page) => expect(page.getByTestId("app")).toBeVisible({ timeout: 120_000 });

test("opens without a network, and offers a newer version", async ({ page, context }) => {
  await page.goto("/#/editor");
  await appShows(page);
  // The first visit fills the cache, then takes the page over.
  await page.waitForFunction(() => navigator.serviceWorker.controller, undefined, { timeout: 60_000 });
  const name = uniqueName("flight");
  await newChart(page, CHART, name);
  await saveChart(page);

  await context.setOffline(true);
  const asked: string[] = [];
  context.on("request", (request) => {
    if (request.url().startsWith("http://127.0.0.1")) asked.push(request.url().split(/[?#]/)[0]);
  });
  await page.reload();
  await appShows(page);
  await page.getByTestId(`file-${name}`).click();
  await waitForPreview(page);
  // Nothing the app asked for is missing from the offline copy.
  const missing = await page.evaluate(async (urls) => {
    const held = await Promise.all(urls.map((url) => caches.match(url)));
    return urls.filter((_, index) => !held[index]);
  }, [...new Set(asked)]);
  expect(asked.length).toBeGreaterThan(5);
  expect(missing).toEqual([]);

  // A new build on the server: the page says so, and waits to be told.
  await context.setOffline(false);
  const original = fs.readFileSync(built, "utf8");
  try {
    fs.writeFileSync(built, original.replace('const VERSION = "', 'const VERSION = "next-'));
    await page.evaluate(async () => (await navigator.serviceWorker.getRegistration())!.update());
    const prompt = page.getByRole("status").filter({ hasText: "Update available" });
    await expect(prompt).toBeVisible({ timeout: 60_000 });

    await prompt.getByRole("button", { name: "Reload" }).click();
    await expect(prompt).toBeHidden({ timeout: 60_000 });
    await appShows(page);
    await expect
      .poll(() => page.evaluate(() => caches.keys()).catch(() => []))
      .toEqual([expect.stringMatching(/^chordc-site-next-/)]);
    await page.getByTestId(`file-${name}`).click();
    await expect(page.locator(".cm-content")).toContainText("E2E Song");
  } finally {
    fs.writeFileSync(built, original);
  }
});
