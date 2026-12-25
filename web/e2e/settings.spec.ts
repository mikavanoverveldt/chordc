import { CHART, expect, newChart, openEditor, setAutosaveMode, test } from "./helpers";

test.describe("app settings", () => {
  test("changes theme and typography live", async ({ page }) => {
    await openEditor(page);
    await page.getByTestId("open-options").click();
    const window = page.getByTestId("options-dialog");
    await expect(window).toBeVisible();
    await expect(window.getByRole("tab", { name: "Appearance" })).toHaveAttribute(
      "aria-selected",
      "true",
    );

    await window.getByRole("radiogroup", { name: "Theme" }).getByText("Dark").click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await window.getByRole("radio", { name: "Blue" }).check();
    await expect(page.locator("html")).toHaveAttribute("data-accent", "blue");
    await window.getByLabel("App font").selectOption("serif");
    await expect
      .poll(() =>
        page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--font")),
      )
      .toContain("Georgia");

    await window.getByRole("tab", { name: "About" }).click();
    await expect(window.locator('[data-setting="version"]')).toContainText(/Version \d+\.\d+\.\d+/);

    await window.getByLabel("Search settings").fill("autosave");
    await expect(window.locator('[data-setting="autosave"]')).toBeVisible();
    await expect(window.locator('[data-setting="theme"]')).toHaveCount(0);

    await page.keyboard.press("Escape");
    await expect(window).toHaveCount(0);

    await page.reload();
    await expect(page.getByTestId("app")).toBeVisible();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await expect(page.locator("html")).toHaveAttribute("data-accent", "blue");

    // The e2e folder is shared: put the defaults back.
    await page.getByTestId("open-options").click();
    await page.locator('[data-setting="theme"]').getByRole("button", { name: "Reset" }).click();
    await page.locator('[data-setting="accent"]').getByRole("button", { name: "Reset" }).click();

    // System (the default) follows the device; Light does not.
    const theme = page.getByRole("radiogroup", { name: "Theme" });
    await expect(theme.getByRole("radio", { name: "System" })).toBeChecked();
    await page.emulateMedia({ colorScheme: "dark" });
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await page.emulateMedia({ colorScheme: "light" });
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
    await theme.getByText("Light").click();
    await page.emulateMedia({ colorScheme: "dark" });
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");

    const saved = page.waitForResponse(
      (response) => response.request().method() === "PUT" && !!response.request().postData()?.includes('"theme":"system"'),
    );
    await page.locator('[data-setting="theme"]').getByRole("button", { name: "Reset" }).click();
    await saved;
  });

  test("autosave mode and delay are saved", async ({ page }) => {
    await openEditor(page);
    await setAutosaveMode(page, "off");
    await page.getByTestId("open-options").click();
    const window = page.getByTestId("options-dialog");
    await window.getByRole("tab", { name: "Compile and save" }).click();
    await expect(window.getByLabel("Autosave mode")).toHaveValue("off");
    await window.getByLabel("Autosave delay in milliseconds").fill("2000");
    await page.keyboard.press("Escape");

    await page.reload();
    await expect(page.getByTestId("app")).toBeVisible();
    await page.getByTestId("open-options").click();
    await page.getByRole("tab", { name: "Compile and save" }).click();
    await expect(page.getByLabel("Autosave mode")).toHaveValue("off");
    await expect(page.getByLabel("Autosave delay in milliseconds")).toHaveValue("2000");
    await setAutosaveMode(page, "draft");
  });

  test("sheet options edit the chart metadata in the source", async ({ page }) => {
    await openEditor(page);
    await newChart(page, CHART);
    const source = page.locator(".cm-content");
    await expect(source).toContainText("title: E2E Song");

    await page.getByRole("button", { name: "Sheet options" }).click();
    const window = page.getByTestId("sheet-options");
    await window.getByLabel("Title").fill("Renamed Song");
    await page.keyboard.press("Escape");
    await expect(source).toContainText("title: Renamed Song");
  });
});
