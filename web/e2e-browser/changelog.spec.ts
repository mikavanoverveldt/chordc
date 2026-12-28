import { expect, test } from "@playwright/test";
import fs from "node:fs";

test("the changelog page mirrors CHANGELOG.md", async ({ page }) => {
  const source = fs.readFileSync(new URL("../../CHANGELOG.md", import.meta.url), "utf8");
  const lines = source.split(/\r?\n/).filter((line) => line.trim());
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await page.getByRole("link", { name: "Changelog" }).click();
  await expect(page).toHaveTitle("Changelog - chordc");
  const shown = await page.locator("main :is(h1, h2, h3, li)").allTextContents();
  const plain = lines.map((line) =>
    line
      .replace(/^(#+|-) /, "")
      .split(/(`[^`]+`)/)
      .map((part) => (part.startsWith("`") ? part.slice(1, -1) : part.replace(/\[([^\]]+)\]\([^)]+\)/g, "$1").replaceAll("**", "")))
      .join(""),
  );
  expect(shown).toEqual(plain);
});
