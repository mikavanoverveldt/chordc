import {
  CHART,
  expect,
  newChart,
  openEditor,
  replaceSource,
  saveChart,
  setAutosaveMode,
  test,
  uniqueName,
} from "./helpers";

test.describe("file journeys", () => {
  test("create, save, autosave, reopen, rename and delete a chart", async ({ page }) => {
    await openEditor(page);
    const name = uniqueName("journey");
    await newChart(page, CHART, name);
    await saveChart(page);
    await expect(page.locator(".toast").last()).toContainText(`Saved ${name}`);

    const saved = await page.request.get(`/api/file?path=${encodeURIComponent(name)}`);
    expect(saved.ok()).toBe(true);
    expect((await saved.json()).source).toContain("E2E Song");

    // File autosave writes after the configured idle delay.
    await setAutosaveMode(page, "file");
    await replaceSource(page, CHART.replace("E2E Song", "Autosaved Song"));
    await expect
      .poll(
        async () => {
          const response = await page.request.get(`/api/file?path=${encodeURIComponent(name)}`);
          return (await response.json()).source as string;
        },
        { timeout: 15_000 },
      )
      .toContain("Autosaved Song");
    await setAutosaveMode(page, "draft");

    // Close the tab, then reopen the saved chart from the tree.
    await page.keyboard.press("Control+s");
    await expect(page.getByTestId("active-file")).not.toContainText("●");
    await page.getByLabel(`Close ${name}`).click();
    await expect(page.getByLabel(`Close ${name}`)).toHaveCount(0);
    await page.getByTestId(`file-${name}`).click();
    await expect(page.getByTestId("active-file")).toContainText(name);
    await expect(page.locator(".cm-content")).toContainText("Autosaved Song");

    // Rename through the row action.
    await replaceSource(page, CHART.replace("E2E Song", "Unsaved rename"));
    await expect(page.getByTestId("active-file")).toContainText("●");
    const renamed = uniqueName("renamed");
    const row = page.getByTestId(`file-${name}`).locator("xpath=ancestor::div[contains(@class,'tree-row')]");
    await row.hover();
    page.once("dialog", (dialog) => void dialog.accept(renamed));
    await page.getByRole("button", { name: `Rename ${name}` }).click();
    await expect(page.getByTestId(`file-${renamed}`)).toBeVisible();
    await expect(page.getByTestId("active-file")).toContainText(renamed);
    await expect(page.getByTestId("active-file")).toContainText("●");
    const afterRename = await page.request.get(`/api/file?path=${encodeURIComponent(renamed)}`);
    expect((await afterRename.json()).source).toContain("Autosaved Song");

    // Delete it again and accept the confirmation.
    const newRow = page.getByTestId(`file-${renamed}`).locator("xpath=ancestor::div[contains(@class,'tree-row')]");
    await newRow.hover();
    page.once("dialog", (dialog) => void dialog.accept());
    await page.getByRole("button", { name: `Delete ${renamed}` }).click();
    await expect(page.getByTestId(`file-${renamed}`)).toHaveCount(0);
    await expect(page.locator(".toast").last()).toContainText(`Deleted ${renamed}`);
  });

  test("keeps each chart's source when switching tabs", async ({ page }) => {
    await openEditor(page);
    const first = uniqueName("switch-a");
    const second = uniqueName("switch-b");

    await newChart(page, CHART.replace("E2E Song", "First Tab Song"), first);
    await saveChart(page);
    await newChart(page, CHART.replace("E2E Song", "Second Tab Song"), second);
    await saveChart(page);

    await page.getByTestId(`tab-${first}`).click();
    await expect(page.locator(".cm-content")).toContainText("First Tab Song");
    await page.getByTestId(`tab-${second}`).click();
    await expect(page.locator(".cm-content")).toContainText("Second Tab Song");
    await expect(page.locator(".cm-content")).not.toContainText("First Tab Song");
  });

  test("restores drafts only in their original folder", async ({ page }) => {
    await openEditor(page);
    await setAutosaveMode(page, "draft");
    const name = uniqueName("folder-draft");
    await newChart(page, CHART, name);
    await saveChart(page);
    const tree = await (await page.request.get("/api/tree")).json();
    const draft = CHART.replace("E2E Song", "Draft from original folder");
    await replaceSource(page, draft);
    const key = `chordc.tabs.v2:${tree.folder}`;
    await expect.poll(() => page.evaluate((storageKey) =>
      localStorage.getItem(storageKey), key)).toContain("Draft from original folder");
    await page.reload();
    await expect(page.locator(".cm-content")).toContainText("Draft from original folder");

    await page.route("**/api/tree", (route) => route.fulfill({
      json: { ...tree, folder: tree.folder + "-other", entries: tree.entries.filter(
        (entry: { path: string }) => entry.path === name,
      ) },
    }));
    await page.route("**/api/preferences", (route) => route.request().method() === "GET"
      ? route.fulfill({ json: { ok: true, exists: true, preferences: {
        autosave: "file", autosaveDelayMs: 300,
      } } })
      : route.continue());
    await page.reload();
    await expect(page.getByTestId("welcome")).toBeVisible();
    await page.getByTestId(`file-${name}`).click();
    await expect(page.locator(".cm-content")).toContainText("E2E Song");
    await expect(page.locator(".cm-content")).not.toContainText("Draft from original folder");
    expect((await (await page.request.get(`/api/file?path=${encodeURIComponent(name)}`)).json()).source)
      .toBe(CHART);
    expect(await page.evaluate((storageKey) => localStorage.getItem(storageKey), key))
      .toContain("Draft from original folder");
  });

  test("recovers old drafts without automatically overwriting files", async ({ page }) => {
    const tree = await (await page.request.get("/api/tree")).json();
    const file = tree.entries.find((entry: { kind: string }) => entry.kind === "file");
    const saved = await (await page.request.get(`/api/file?path=${encodeURIComponent(file.path)}`)).json();
    await page.addInitScript(({ path, source }) => {
      localStorage.setItem("chordc.tabs.v2", JSON.stringify({
        activeId: "legacy", tabs: [{ id: "legacy", path, name: path,
          source: "C F # Legacy unsaved draft", savedSource: source }],
      }));
    }, { path: file.path, source: saved.source });
    await page.route("**/api/preferences", (route) => route.request().method() === "GET"
      ? route.fulfill({ json: { ok: true, exists: true, preferences: {
        autosave: "file", autosaveDelayMs: 300,
      } } })
      : route.continue());
    const writes: string[] = [];
    page.on("request", (request) => {
      if (new URL(request.url()).pathname === "/api/file" && request.method() === "POST") {
        writes.push(request.postData() ?? "");
      }
    });
    await openEditor(page);
    await expect(page.locator(".cm-content")).toContainText("Legacy unsaved draft");
    await expect.poll(() => page.evaluate((folder) =>
      localStorage.getItem(`chordc.tabs.v2:${folder}`), tree.folder))
      .toContain('"path":null');
    expect((await (await page.request.get(`/api/file?path=${encodeURIComponent(file.path)}`)).json()).source)
      .toBe(saved.source);
    expect(writes).toEqual([]);
  });

  test("starts on the library with no tab open", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByTestId("app-home")).toBeVisible();

    await page.goto("/#/editor");
    await expect(page.getByTestId("welcome")).toBeVisible();
    await expect(page.getByRole("tab", { name: /Sample song/ })).toHaveCount(0);
  });

  test("keeps top-bar actions in place with no chart open", async ({ page }) => {
    await openEditor(page);
    page.on("dialog", (dialog) => void dialog.accept());
    while ((await page.locator(".tab-close").count()) > 0) {
      await page.locator(".tab-close").first().click();
    }

    await expect(page.getByTestId("welcome")).toBeVisible();
    await expect(
      page.getByRole("tablist", { name: "Open charts" }).getByRole("button", { name: "New chart" }),
    ).toBeVisible();

    const bar = await page.locator(".topbar").boundingBox();
    const settings = await page.getByTestId("open-options").boundingBox();
    if (!bar || !settings) throw new Error("top bar did not render");
    expect(settings.x).toBeGreaterThan(bar.x + bar.width / 2);

    const border = await page
      .getByTestId("open-options")
      .evaluate((node) => getComputedStyle(node).border);
    const exportBorder = await page
      .getByTestId("export-menu")
      .evaluate((node) => getComputedStyle(node).border);
    expect(border).toBe(exportBorder);
  });

  test("opens the chart library and returns to the editor", async ({ page }) => {
    await openEditor(page);
    const name = uniqueName("home");
    await newChart(page, CHART.replace("E2E Song", "Home Song"), name);
    await saveChart(page);

    await page.getByTestId("topbar-home").click();
    await expect(page.getByTestId("app-home")).toBeVisible();
    await expect(page.getByTestId("home-screen")).toBeVisible();
    const row = page.getByTestId(`home-chart-${name}`);
    await expect(row).toContainText("Home Song");

    await row.hover();
    await row.getByRole("button", { name: "Edit Home Song" }).click();
    await expect(page.getByTestId("app")).toBeVisible();
    await expect(page.getByTestId("active-file")).toContainText(name);

    await page.getByTestId("topbar-home").click();
    await expect(page.getByTestId("app-home")).toBeVisible();
  });

  test("renames and deletes from the sidebar context menu with undo", async ({ page }) => {
    await openEditor(page);
    await setAutosaveMode(page, "off");
    const name = uniqueName("context");
    const renamed = uniqueName("context-renamed");

    await newChart(page, CHART, name);
    await saveChart(page);
    await replaceSource(page, CHART.replace("E2E Song", "Unsaved E2E Song"));

    await page.getByTestId(`file-${name}`).click({ button: "right" });
    await page
      .getByRole("menu", { name: `Actions for ${name}` })
      .getByRole("menuitem", { name: "Rename" })
      .click();
    const renameDialog = page.getByTestId("sidebar-rename-dialog");
    await renameDialog.getByLabel("New chart name").fill(renamed);
    await renameDialog.getByRole("button", { name: "Rename" }).click();

    await expect(page.getByTestId(`file-${renamed}`)).toBeVisible();
    await expect(page.getByTestId("active-file")).toContainText(renamed);
    await expect(page.locator(".cm-content")).toContainText("Unsaved E2E Song");

    await page.getByTestId(`file-${renamed}`).click({ button: "right" });
    await page
      .getByRole("menu", { name: `Actions for ${renamed}` })
      .getByRole("menuitem", { name: "Delete" })
      .click();
    const deleteDialog = page.getByTestId("sidebar-delete-dialog");
    await expect(deleteDialog).toContainText("Unsaved changes");
    await deleteDialog.getByTestId("sidebar-delete-confirm").click();

    await expect(page.getByTestId(`file-${renamed}`)).toHaveCount(0);
    await expect(page.locator(".toast").last()).toContainText("Deleted 1 chart");
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(page.getByTestId(`file-${renamed}`)).toBeVisible();
    await expect(page.locator(".toast").last()).toContainText("Restored 1 chart");
    await setAutosaveMode(page, "draft");
  });

  test("creates a folder and filters the tree", async ({ page }) => {
    await openEditor(page);
    const folder = `folder-${Date.now().toString(36)}`;
    const first = uniqueName("filter-a");
    const second = uniqueName("filter-b");

    const folderDialog = page.waitForEvent("dialog");
    page.once("dialog", (dialog) => void dialog.accept(folder));
    await page.getByRole("button", { name: "New folder" }).click();
    await folderDialog;
    await expect(page.getByRole("button", { name: folder, exact: false })).toBeVisible();

    await newChart(page, CHART, first);
    await saveChart(page);
    await expect(page.getByTestId(`file-${first}`)).toBeVisible();

    await page.getByPlaceholder("Filter files…").fill(second);
    await expect(page.getByTestId(`file-${first}`)).toHaveCount(0);
    await page.getByPlaceholder("Filter files…").fill("");
    await expect(page.getByTestId(`file-${first}`)).toBeVisible();

    await page.getByRole("button", { name: folder, exact: false }).first().hover();
    page.once("dialog", (dialog) => void dialog.accept());
    await page.getByRole("button", { name: `Delete folder ${folder}`, exact: true }).click();
    await expect(page.getByRole("button", { name: folder, exact: true })).toHaveCount(0);
    await page.getByRole("button", { name: "Undo", exact: true }).click();
    await expect(page.getByRole("button", { name: folder, exact: true })).toBeVisible();
  });

  test("a chart changed on disk reloads quietly, or asks when there are edits", async ({ page }) => {
    await openEditor(page);
    const name = uniqueName("outside");
    await newChart(page, CHART, name);
    await saveChart(page);

    const { token } = await (await page.request.get("/api/session")).json();
    const editElsewhere = async (title: string) => {
      const response = await page.request.post("/api/file", {
        headers: { "X-Chordc-Token": token },
        data: { path: name, source: CHART.replace("E2E Song", title) },
      });
      expect(response.ok()).toBe(true);
      await page.evaluate(() => window.dispatchEvent(new Event("focus")));
    };
    const onDisk = async () =>
      (await (await page.request.get(`/api/file?path=${name}`)).json()).source as string;
    const content = page.locator(".cm-content");

    // Clean tab: follows the disk, and undo cannot revive the older text.
    await editElsewhere("Second Song");
    await expect(content).toContainText("Second Song");
    await content.click();
    await page.keyboard.press("Control+z");
    await expect(content).toContainText("Second Song");
    await expect(page.getByTestId("active-file")).not.toContainText("●");

    // Edited tab: nothing is overwritten until the user chooses.
    await replaceSource(page, CHART.replace("E2E Song", "My Song"));
    await editElsewhere("Third Song");
    const dialog = page.getByTestId("conflict-dialog");
    await expect(dialog).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await page.keyboard.press("Control+s");
    await expect(dialog).toBeVisible();
    expect(await onDisk()).toContain("Third Song");
    await dialog.getByRole("button", { name: "Overwrite with mine" }).click();
    await expect(dialog).toHaveCount(0);
    expect(await onDisk()).toContain("My Song");
  });
});

test("undo survives a tab switch, but not a change on disk", async ({ page }) => {
  await openEditor(page);
  const first = uniqueName("undo-a");
  const second = uniqueName("undo-b");
  await newChart(page, CHART, first);
  await saveChart(page);
  await newChart(page, CHART, second);
  await saveChart(page);
  const content = page.locator(".cm-content");

  await page.getByTestId(`tab-${first}`).click();
  await replaceSource(page, CHART.replace("E2E Song", "Edited Song"));
  await page.keyboard.press("Control+s");
  await expect(page.getByTestId("active-file")).not.toContainText("●");
  await page.getByTestId(`tab-${second}`).click();
  await page.getByTestId(`tab-${first}`).click();
  await content.click();
  await page.keyboard.press("Control+z");
  await expect(content).toContainText("E2E Song");

  await page.keyboard.press("Control+s");
  await expect(page.getByTestId("active-file")).not.toContainText("●");
  await page.getByTestId(`tab-${second}`).click();
  const { token } = await (await page.request.get("/api/session")).json();
  const response = await page.request.post("/api/file", {
    headers: { "X-Chordc-Token": token },
    data: { path: first, source: CHART.replace("E2E Song", "Disk Song") },
  });
  expect(response.ok()).toBe(true);
  const reload = page.waitForResponse((r) => r.url().includes(`path=${first}`));
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await reload;
  await expect(page.locator(".toast").last()).toContainText("updated from disk");
  await page.getByTestId(`tab-${first}`).click();
  await expect(content).toContainText("Disk Song");
  await content.click();
  await page.keyboard.press("Control+z");
  await expect(content).toContainText("Disk Song");
});

test("reads a song from a folder, then edits it, without writing the chart", async ({ page }) => {
  await openEditor(page);
  await setAutosaveMode(page, "draft");
  const folder = `set-${Date.now().toString(36)}`;
  const first = { path: `${folder}/first.txt`, source: CHART.replace("E2E Song", "First Set Song") };
  const second = { path: `${folder}/second.txt`, source: CHART.replace("E2E Song", "Second Set Song") };
  const { token } = await (await page.request.get("/api/session")).json();
  for (const data of [{ path: folder, folder: true }, first, second]) {
    const response = await page.request.post("/api/file/new", {
      headers: { "X-Chordc-Token": token },
      data,
    });
    expect(response.ok()).toBe(true);
  }

  await page.getByTestId("topbar-home").click();
  const folderButton = page.getByRole("navigation", { name: "Folders" }).getByRole("button", { name: folder });
  await folderButton.click();
  await page.getByTestId(`home-chart-${first.path}`).dblclick();
  const sheet = page.getByRole("region", { name: "Sheet" });
  const key = page.getByRole("group", { name: "Key", exact: true });
  await expect(sheet.locator("canvas").first()).toBeVisible({ timeout: 20_000 });
  await expect(key).toContainText("Key C");

  await page.getByRole("button", { name: "Key up a semitone" }).click();
  await expect(key).toContainText("+1");

  const songs = page.getByRole("complementary", { name: "Songs" });
  await songs.getByRole("button", { name: /Second Set Song/ }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Second Set Song");
  await expect(key).not.toContainText("+1");

  const hide = page.getByRole("button", { name: "Hide song list" });
  const spot = await hide.boundingBox();
  await hide.click();
  await expect(songs).toHaveCount(0);
  await page.keyboard.press("Control+b");
  await expect(songs).toBeVisible();
  expect(await hide.boundingBox()).toEqual(spot);

  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await expect(page.getByTestId("active-file")).toContainText("second");
  await replaceSource(page, second.source.replace("key: C", "key: E"));
  await page.getByRole("button", { name: "View sheet" }).click();
  await expect(key).toContainText("Key E");

  await page.getByRole("button", { name: "Library", exact: true }).click();
  await expect(folderButton).toHaveAttribute("aria-current", "page");
  for (const chart of [first, second]) {
    const file = await (await page.request.get(`/api/file?path=${encodeURIComponent(chart.path)}`)).json();
    expect(file.source).toBe(chart.source);
  }
});

test("shares a song between compilations, then edits a copy or the original", async ({ page }) => {
  await openEditor(page);
  await setAutosaveMode(page, "draft");
  const tag = Date.now().toString(36);
  const [gig, party] = [`gig-${tag}`, `party-${tag}`];
  const first = { path: `shared-${tag}.txt`, source: CHART.replace("E2E Song", `Shared ${tag}`) };
  const second = { path: `other-${tag}.txt`, source: CHART.replace("E2E Song", `Other ${tag}`) };
  const { token } = await (await page.request.get("/api/session")).json();
  for (const data of [first, second]) {
    const response = await page.request.post("/api/file/new", {
      headers: { "X-Chordc-Token": token },
      data,
    });
    expect(response.ok()).toBe(true);
  }
  const books = async () => {
    const library = await (await page.request.get("/api/library")).json();
    return Object.fromEntries(
      library.compilations.map((book: { name: string; charts: string[] }) => [book.name, book]),
    );
  };
  const sourceOf = async (path: string) =>
    (await (await page.request.get(`/api/file?path=${encodeURIComponent(path)}`)).json()).source;

  await page.getByTestId("topbar-home").click();
  await page.getByRole("button", { name: "Refresh library" }).click();
  const nav = page.getByRole("navigation", { name: "Compilations" });
  const row = (path: string) => page.getByTestId(`home-chart-${path}`);
  page.once("dialog", (dialog) => void dialog.accept(gig));
  await page.getByRole("button", { name: "New compilation", exact: true }).click();
  await expect(nav.getByRole("button", { name: gig })).toHaveAttribute("aria-current", "page");

  await page.getByTestId("home-all").click();
  await row(first.path).dragTo(nav.getByRole("button", { name: gig }));
  await expect(page.locator(".toast").last()).toContainText(`Added 1 chart to ${gig}`);
  await row(second.path).click();
  await page.getByTestId("home-action-add").click();
  await page.getByRole("menuitem", { name: gig }).click();
  await expect(nav.getByRole("button", { name: gig })).toContainText("2");

  await row(first.path).click();
  page.once("dialog", (dialog) => void dialog.accept(party));
  await page.getByTestId("home-action-add").click();
  await page.getByRole("menuitem", { name: "New compilation…" }).click();
  await expect(nav.getByRole("button", { name: party })).toHaveAttribute("aria-current", "page");

  await nav.getByRole("button", { name: gig }).click();
  await row(first.path).dblclick();
  const songs = page.getByRole("complementary", { name: "Songs" });
  await expect(songs).toContainText(gig);
  await expect(songs.getByRole("listitem")).toHaveCount(2);

  // A copy: the original and the other compilation stay as they were.
  const question = page.getByTestId("compilation-edit-dialog");
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await question.getByRole("button", { name: "Create a copy" }).click();
  const copy = `shared-${tag} (${gig}).txt`;
  await expect(page.getByTestId("active-file")).toContainText(copy);
  expect((await books())[gig].charts.sort()).toEqual([second.path, copy].sort());
  expect((await books())[party].charts).toEqual([first.path]);
  await replaceSource(page, first.source.replace("key: C", "key: E"));
  await page.keyboard.press("Control+s");
  await expect.poll(() => sourceOf(copy)).toContain("key: E");
  expect(await sourceOf(first.path)).toBe(first.source);

  // View goes back into the compilation, a reload stays there, and the copy is not asked about.
  await page.getByRole("button", { name: "View sheet" }).click();
  await expect(songs).toContainText(gig);
  await page.reload();
  await expect(songs).toContainText(gig);
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await expect(page.getByTestId("active-file")).toContainText(copy);
  await expect(question).toHaveCount(0);

  // In the library the copy says whose it is; the original and the compilation's own view do not.
  await page.getByTestId("topbar-home").click();
  await page.getByTestId("home-all").click();
  await expect(row(copy)).toContainText(`Copy for ${gig}`);
  await expect(row(first.path)).not.toContainText(gig);
  await nav.getByRole("button", { name: gig }).click();
  await expect(row(copy)).not.toContainText(gig);

  // Removed and brought back, it is still a copy, so Edit does not ask.
  await row(copy).click();
  await page.getByTestId("home-action-remove").click();
  await expect(row(copy)).toHaveCount(0);
  await page.getByRole("button", { name: "Undo", exact: true }).click();
  await expect(row(copy)).toBeVisible();
  expect((await books())[gig].copies).toEqual([copy]);
  await page.getByTestId("home-action-edit").click();
  await expect(page.getByTestId("active-file")).toContainText(copy);
  await expect(question).toHaveCount(0);

  // The original, from the library.
  await page.getByTestId("topbar-home").click();
  await nav.getByRole("button", { name: gig }).click();
  await row(second.path).click();
  await page.getByTestId("home-action-edit").click();
  await question.getByRole("button", { name: "Edit original" }).click();
  await expect(page.getByTestId("active-file")).toContainText(second.path);
  await replaceSource(page, second.source.replace("key: C", "key: D"));
  await page.keyboard.press("Control+s");
  await expect.poll(() => sourceOf(second.path)).toContain("key: D");
  await page.getByRole("button", { name: "View sheet" }).click();
  await expect(songs).toContainText(gig);
  await expect(page.getByRole("group", { name: "Key", exact: true })).toContainText("Key D");

  // Removing from a compilation keeps the song, and can be undone.
  await songs.getByRole("button", { name: "Library", exact: true }).click();
  await row(second.path).click();
  await page.getByTestId("home-action-remove").click();
  await expect(row(second.path)).toHaveCount(0);
  await page.getByRole("button", { name: "Undo", exact: true }).click();
  await expect(row(second.path)).toBeVisible();

  // Deleting a compilation leaves its songs, and can be undone.
  page.once("dialog", (dialog) => void dialog.accept());
  await nav.getByRole("button", { name: party }).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Delete" }).click();
  await expect(nav.getByRole("button", { name: party })).toHaveCount(0);
  await page.getByRole("button", { name: "Undo", exact: true }).click();
  await expect(nav.getByRole("button", { name: party })).toBeVisible();
  expect(await sourceOf(first.path)).toBe(first.source);
});

test("a chart created from the library opens in the editor", async ({ page }) => {
  await page.goto("/#/home");
  await page.getByTestId("home-screen").waitFor();
  await newChart(page, CHART);
  await expect(page.getByTestId("app")).toBeVisible();
});

test("a chart made in a library folder is a file there at once", async ({ page }) => {
  await page.goto("/#/home");
  await page.getByTestId("home-screen").waitFor();
  const folder = `new-${Date.now().toString(36)}`;
  page.once("dialog", (dialog) => void dialog.accept(folder));
  await page.getByTestId("home-new-folder").click();
  const folderButton = page.getByRole("navigation", { name: "Folders" }).getByRole("button", { name: folder });
  await folderButton.click();

  const dialog = page.getByTestId("new-chart-dialog");
  for (const name of ["AC-DC Test.txt", "AC-DC Test-2.txt"]) {
    await page.keyboard.press("Control+n");
    await dialog.getByLabel("Title").fill("AC/DC Test");
    await dialog.getByRole("button", { name: "Create" }).click();
    await expect(page.getByTestId("active-file")).toContainText(`${folder}/${name}`);
    await expect(page.getByTestId("active-file")).not.toContainText("●");
    await expect(page.getByTestId(`file-${folder}/${name}`)).toBeVisible();
    await page.keyboard.type("Am");
    await expect(page.locator(".cm-line").last()).toHaveText("Am");
    await page.keyboard.press("Control+s");
    await expect(page.getByTestId("active-file")).not.toContainText("●");
    if (name === "AC-DC Test.txt") await page.getByTestId("topbar-home").click();
  }

  await page.reload();
  await expect(page.locator(".cm-content")).toContainText("AC/DC Test");
  await expect(page.getByText(/Recovered an unsaved draft/)).toHaveCount(0);
  await page.getByTestId("topbar-home").click();
  await folderButton.click();
  await expect(page.getByTestId(`home-chart-${folder}/AC-DC Test.txt`)).toBeVisible();
  await expect(page.getByTestId(`home-chart-${folder}/AC-DC Test-2.txt`)).toBeVisible();
  await page.screenshot({ path: process.env.SHOT || "../artifacts/home-after-create.png" });
});

test("library titles stay readable beside tags, length and play history", async ({ page }) => {
  await page.goto("/#/home");
  const { token } = await (await page.request.get("/api/session")).json();
  const path = `readable-${Date.now().toString(36)}.txt`;
  const title = "Harbour Lights (Acoustic Version)";
  const response = await page.request.post("/api/file/new", {
    headers: { "X-Chordc-Token": token },
    data: { path, source: `---\ntitle: ${title}\nartist: The Paper Lanterns\ntags: wedding, slow\nduration: 3:45\n---\n\nC G\n` },
  });
  expect(response.ok()).toBe(true);
  const { folder } = await (await page.request.get("/api/library")).json();
  await page.evaluate(([key, value]) => localStorage.setItem(key, value), [
    `chordc.played:${folder}`,
    JSON.stringify({ [path]: { at: Date.now(), count: 12 } }),
  ]);
  await page.reload();
  const name = page.getByTestId(`home-chart-${path}`).locator(".home-title");
  for (const width of [390, 768, 820, 1000, 1001, 1101, 1201, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    const box = await name.evaluate((node) => ({
      width: node.clientWidth,
      cut: node.scrollWidth > node.clientWidth || node.scrollHeight > node.clientHeight + 1,
    }));
    expect(box.cut, `title cut at ${width}px`).toBe(false);
    expect(box.width, `title column at ${width}px`).toBeGreaterThan(130);
  }
});
