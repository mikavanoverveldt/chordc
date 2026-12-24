import { expect, test as base, type Page } from "@playwright/test";

/**
 * Start every browser context from an empty editor state, but keep drafts
 * across reloads within one test (crash-recovery journey).
 */
export const test = base.extend({
  page: async ({ page }, run) => {
    await page.addInitScript(() => {
      if (!sessionStorage.getItem("chordc-e2e-cleared")) {
        localStorage.clear();
        sessionStorage.setItem("chordc-e2e-cleared", "1");
      }
    });
    await run(page);
  },
});

export { expect };

/** Open the editor and wait until the shell and CodeMirror are ready. */
export async function openEditor(page: Page): Promise<void> {
  await page.goto("/#/editor");
  await expect(page.getByTestId("app")).toBeVisible({ timeout: 20_000 });
}

/** Replace the whole CodeMirror document. */
export async function replaceSource(page: Page, source: string): Promise<void> {
  const content = page.locator(".cm-content");
  await content.click();
  await page.keyboard.press("Control+a");
  await page.keyboard.insertText(source);
}

/** Wait until the compiler has produced a real PDF page. */
export async function waitForPreview(page: Page): Promise<void> {
  await expect(page.getByTestId("statusbar")).toContainText(/Compiled in/, { timeout: 20_000 });
  const canvas = page.locator(".preview-canvas").first();
  await expect(canvas).toBeVisible({ timeout: 20_000 });
  await expect
    .poll(
      async () => canvas.evaluate((node: HTMLCanvasElement) => node.width),
      { timeout: 20_000 },
    )
    .toBeGreaterThan(0);
}

/** Set the server-backed autosave preference through the Options dialog. */
export async function setAutosaveMode(
  page: Page,
  mode: "off" | "draft" | "file",
): Promise<void> {
  const dialog = page.getByTestId("options-dialog");
  if ((await dialog.count()) === 0) {
    await page.getByTestId("open-options").click();
    await expect(dialog).toBeVisible();
  }
  await page.getByRole("tab", { name: "Compile and save" }).click();
  await page.getByLabel("Autosave mode").selectOption(mode);
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("options-dialog")).toHaveCount(0);
}

/** Create a chart file (titled after `name`, if given) and type `source` into it. */
export async function newChart(page: Page, source: string, name = uniqueName()): Promise<void> {
  await page.keyboard.press("Control+n");
  const dialog = page.getByTestId("new-chart-dialog");
  await dialog.getByLabel("Title").fill(name.replace(/\.txt$/, ""));
  await dialog.getByLabel("Artist").fill("Test Artist");
  await dialog.getByRole("button", { name: "Create" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByTestId("active-file")).toContainText(name);
  await replaceSource(page, source);
}

export const CHART = `---
title: E2E Song
artist: Test Artist
key: C
---

: Verse 1
C G Am F
C G F G

: Chorus
F G C Am
F G C C
`;

export function uniqueName(prefix = "e2e"): string {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}.txt`;
}

/** A new chart already has its file, so saving asks nothing. */
export async function saveChart(page: Page): Promise<void> {
  await page.keyboard.press("Control+s");
  await expect(page.getByTestId("active-file")).not.toContainText("●", { timeout: 15_000 });
}
