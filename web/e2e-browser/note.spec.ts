import { expect, test } from "@playwright/test";

test("the site note can be closed, and stays closed after a reload", async ({ page }) => {
  await page.goto("/");
  const note = page.locator(".site-note");
  await expect(note).toContainText("Google Drive is optional");
  await note.getByRole("button", { name: "Close" }).click();
  await expect(note).toBeHidden();
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(note).toBeHidden();
});

test("the site note closes when storage is unavailable", async ({ page }) => {
  await page.addInitScript(() => {
    Storage.prototype.getItem = Storage.prototype.setItem = () => {
      throw new Error("blocked");
    };
  });
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Close" }).press("Enter");
  await expect(page.locator(".site-note")).toBeHidden();
});
