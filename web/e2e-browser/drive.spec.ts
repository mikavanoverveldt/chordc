/**
 * The Drive library of the browser build in real Chromium, with Google faked:
 * the two sign-in/picker scripts are stubs and www.googleapis.com is the
 * in-memory Drive below. Playwright answers CORS itself, so CORS is not tested.
 * It needs a build with dummy values, so it skips itself otherwise:
 *   VITE_GOOGLE_CLIENT_ID=x VITE_GOOGLE_API_KEY=x VITE_GOOGLE_APP_ID=1 npm run test:e2e:browser
 */
import { createHash } from "node:crypto";
import { expect, test, type BrowserContext, type Page, type Route } from "@playwright/test";
import { replaceSource, saveChart, waitForPreview } from "../e2e/helpers";

const GIS_STUB = `
window.google = window.google || {};
window.google.accounts = { oauth2: { initTokenClient: (config) => ({
  requestAccessToken: () => setTimeout(() => config.callback(
    { access_token: "fake-token-" + Date.now(), expires_in: 3600, scope: config.scope }), 50),
}) } };`;

const GAPI_STUB = `
window.gapi = { load: (name, { callback }) => {
  const chain = (target) => new Proxy(target, { get: (t, key) => key in t ? t[key] : () => chain(t) });
  let done;
  window.google = window.google || {};
  window.google.picker = {
    ViewId: { DOCS: "docs" }, DocsViewMode: { LIST: "list" },
    Feature: { MULTISELECT_ENABLED: "multi" }, Action: { PICKED: "picked", CANCEL: "cancel" },
    DocsView: function () { return chain({}); },
    PickerBuilder: function () {
      const picker = { setVisible: (on) => on && setTimeout(() => done({ action: "picked", docs: [{ id: "outside1" }] }), 50) };
      const builder = chain({ setCallback: (f) => { done = f; return builder; }, build: () => picker });
      return builder;
    },
  };
  callback();
} };`;

const FOLDER = "application/vnd.google-apps.folder";

type Item = {
  id: string;
  name: string;
  mimeType: string;
  parents: string[];
  appProperties: Record<string, string>;
  createdTime: string;
  modifiedTime: string;
  content: Buffer | null;
  /** drive.file: files of others show only once picked. */
  visible: boolean;
};

class FakeDrive {
  files = new Map<string, Item>();
  tokens = new Set<string>();
  revoked = new Set<string>();
  /** Delay the next request this matches, once. */
  slow: { match: (method: string, path: string) => boolean; ms: number; started: boolean; done: boolean } | null = null;
  unexpected: string[] = [];
  /** Most file downloads that were in flight together. */
  downloading = 0;
  together = 0;
  private clock = 0;
  private ids = 0;

  add(item: Partial<Item> & { id: string; name: string }): Item {
    const now = new Date(Date.UTC(2026, 0, 1, 0, 0, ++this.clock)).toISOString();
    const full: Item = {
      mimeType: "text/plain", parents: ["root"], appProperties: {}, content: null,
      visible: true, createdTime: now, modifiedTime: now, ...item,
    };
    this.files.set(full.id, full);
    return full;
  }

  named(name: string): Item | undefined {
    return [...this.files.values()].find((item) => item.name === name);
  }

  text(name: string): string {
    return this.named(name)?.content?.toString("utf8") ?? "";
  }

  private meta(item: Item) {
    const { content, visible: _visible, ...rest } = item;
    return {
      ...rest,
      trashed: false,
      capabilities: { canAddChildren: true },
      ...(content && {
        size: String(content.length),
        sha256Checksum: createHash("sha256").update(content).digest("hex"),
      }),
    };
  }

  handle = async (route: Route) => {
    const request = route.request();
    const method = request.method();
    const url = new URL(request.url());
    const path = url.pathname;
    const headers = await request.allHeaders();
    const reply = (status: number, body: unknown) =>
      route.fulfill({
        status,
        headers: { "access-control-allow-origin": "*" },
        contentType: Buffer.isBuffer(body) ? "application/octet-stream" : "application/json",
        body: Buffer.isBuffer(body) ? body : JSON.stringify(body),
      });

    const token = headers.authorization?.replace("Bearer ", "") ?? "";
    if (!token.startsWith("fake-token-") || this.revoked.has(token)) {
      return reply(401, { error: { message: "Invalid Credentials" } });
    }
    this.tokens.add(token);
    if (this.slow && !this.slow.started && this.slow.match(method, path)) {
      const slow = this.slow;
      slow.started = true;
      await new Promise((resolve) => setTimeout(resolve, slow.ms));
      slow.done = true;
    }

    const body = request.postDataBuffer() ?? Buffer.alloc(0);
    if (path === "/drive/v3/about") {
      return reply(200, { user: { emailAddress: "alice@example.test", permissionId: "perm-alice" } });
    }
    if (path === "/drive/v3/files/generateIds") return reply(200, { ids: [`made${++this.ids}`] });
    if (path === "/drive/v3/files" && method === "GET") {
      const files = [...this.files.values()].filter((item) => item.visible);
      return reply(200, { files: files.map((item) => this.meta(item)) });
    }
    if (path === "/drive/v3/files" && method === "POST") {
      return reply(200, this.meta(this.add(JSON.parse(body.toString("utf8")))));
    }
    if (path === "/upload/drive/v3/files" && method === "POST") {
      const boundary = /boundary=(\S+)/.exec(headers["content-type"])![1];
      const mark = Buffer.from(`\r\n--${boundary}`);
      const first = body.indexOf("\r\n\r\n") + 4;
      const middle = body.indexOf(mark, first);
      const second = body.indexOf("\r\n\r\n", middle) + 4;
      const meta = JSON.parse(body.subarray(first, middle).toString("utf8"));
      const content = Buffer.from(body.subarray(second, body.indexOf(mark, second)));
      return reply(200, this.meta(this.add({ ...meta, content })));
    }

    const item = this.files.get(path.split("/").pop()!);
    if (!item?.visible) return reply(404, { error: { message: "File not found" } });
    if (method === "GET") {
      if (url.searchParams.get("alt") !== "media") return reply(200, this.meta(item));
      this.together = Math.max(this.together, ++this.downloading);
      await new Promise((resolve) => setTimeout(resolve, 100));
      this.downloading -= 1;
      return reply(200, item.content);
    }
    if (method === "PATCH") {
      if (path.startsWith("/upload/")) item.content = Buffer.from(body);
      else Object.assign(item, JSON.parse(body.toString("utf8")));
      item.modifiedTime = new Date(Date.UTC(2026, 0, 1, 0, 0, ++this.clock)).toISOString();
      return reply(200, this.meta(item));
    }
    this.unexpected.push(`${method} ${path}`);
    return reply(400, { error: { message: "unexpected" } });
  };
}

async function fakeGoogle(context: BrowserContext): Promise<FakeDrive> {
  const drive = new FakeDrive();
  const script = (body: string) => (route: Route) =>
    route.fulfill({ contentType: "text/javascript", body });
  await context.route("https://accounts.google.com/gsi/client", script(GIS_STUB));
  await context.route("https://apis.google.com/js/api.js", script(GAPI_STUB));
  await context.route("https://www.googleapis.com/**", drive.handle);
  return drive;
}

const chart = (title: string, line: string) =>
  `---\ntitle: ${title}\nkey: C\n---\n\n: Verse\n${line}\n`;
const activeFile = (page: Page) => page.getByTestId("active-file");

test.skip(!process.env.VITE_GOOGLE_CLIENT_ID, "needs a build with dummy VITE_GOOGLE_* values");

test("the Drive library against a faked Google", async ({ context, page }) => {
  const drive = await fakeGoogle(context);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (/Content Security Policy/i.test(message.text())) errors.push(message.text());
  });
  drive.add({ id: "outside1", name: "picked-song.txt", visible: false, content: Buffer.from(chart("Picked Song", "Am F C G")) });

  await test.step("sign in from the storage dialog and switch to Drive", async () => {
    await page.goto("/");
    await page.getByRole("button", { name: "This browser" }).first().click({ timeout: 120_000 });
    const dialog = page.getByTestId("storage-dialog");
    await dialog.getByRole("button", { name: "Sign in with Google" }).click();
    // Signing in from the dialog switches, which reloads the page.
    await expect(page.getByTestId("home-open-drive")).toBeVisible({ timeout: 120_000 });
    expect(await page.evaluate(() => localStorage.getItem("chordc.storage"))).toBe("drive");
  });

  await test.step("create, edit and save: the chart and its PDF reach Drive", async () => {
    await page.getByRole("button", { name: "New chart" }).first().click();
    const dialog = page.getByTestId("new-chart-dialog");
    await dialog.getByLabel("Title").fill("drive-song");
    await dialog.getByRole("button", { name: "Create" }).click();
    await expect(activeFile(page)).toContainText("drive-song.txt");
    await replaceSource(page, chart("Drive Song", "C G Am F"));
    await saveChart(page);
    await expect.poll(() => drive.text("drive-song.txt")).toContain("C G Am F");
    await expect.poll(() => drive.named("drive-song.pdf")?.content?.subarray(0, 5).toString(), { timeout: 30_000 }).toBe("%PDF-");
    const root = [...drive.files.values()].find((item) => item.appProperties.chordc === "library")!;
    expect(root.mimeType).toBe(FOLDER);
    expect(drive.named("drive-song.txt")!.parents).toEqual([root.id]);
  });

  await test.step("a reload stays signed in and shows the chart", async () => {
    await page.reload();
    await expect(activeFile(page)).toContainText("drive-song.txt", { timeout: 120_000 });
    await expect(page.locator(".cm-content")).toContainText("C G Am F");
    await expect(page.getByTestId("storage-dialog")).toHaveCount(0);
    expect(drive.tokens.size, "no second sign-in").toBe(1);
    await waitForPreview(page);
  });

  await test.step("the preview keeps responding while a Drive call is slow", async () => {
    drive.slow = { match: (method, path) => method === "PATCH" && path.startsWith("/upload/"), ms: 3000, started: false, done: false };
    await replaceSource(page, chart("Drive Song", "F G Am C"));
    await page.keyboard.press("Control+s");
    await expect.poll(() => drive.slow!.started, { intervals: [20] }).toBe(true);
    const long = chart("Drive Song", Array.from({ length: 90 }, () => "C G Am F").join("\n"));
    const started = Date.now();
    await replaceSource(page, long);
    await expect.poll(() => page.locator(".preview-canvas").count(), { timeout: 10_000, intervals: [50] }).toBeGreaterThan(1);
    const elapsed = Date.now() - started;
    expect(drive.slow.done, "the Drive call was still pending").toBe(false);
    test.info().annotations.push({ type: "compile during slow Drive call", description: `${elapsed} ms` });
    console.log(`compile during a 3 s Drive call: ${elapsed} ms`);
    expect(elapsed).toBeLessThan(2500);
    await saveChart(page);
    await expect.poll(() => drive.text("drive-song.txt"), { timeout: 20_000 }).toBe(long);
  });

  await test.step("pick a file", async () => {
    drive.files.get("outside1")!.visible = true; // what picking grants
    await page.getByRole("button", { name: "Open from Google Drive…" }).first().click();
    await expect(activeFile(page)).toContainText("picked-song.txt", { timeout: 30_000 });
    await expect(page.locator(".cm-content")).toContainText("Am F C G");
  });

  await test.step("an expired token asks to sign in; renewing saves the edits", async () => {
    for (const token of drive.tokens) drive.revoked.add(token);
    const edited = chart("Picked Song", "Dm G C Am");
    await replaceSource(page, edited);
    await page.keyboard.press("Control+s");
    const dialog = page.getByTestId("storage-dialog");
    await expect(dialog.getByText("Sign in to Google Drive again.")).toBeVisible({ timeout: 30_000 });
    expect(drive.text("picked-song.txt")).not.toContain("Dm G C Am");
    await dialog.getByRole("button", { name: "Sign in with Google" }).click();
    await expect(dialog.getByText("alice@example.test")).toBeVisible({ timeout: 30_000 });
    await page.keyboard.press("Escape");
    await expect(page.locator(".cm-content")).toContainText("Dm G C Am");
    // No Save here: the autosave that failed must be retried by itself.
    await expect.poll(() => drive.text("picked-song.txt"), { timeout: 30_000 }).toBe(edited);
  });

  await test.step("new charts are downloaded side by side", async () => {
    for (let i = 0; i < 12; i++) {
      drive.add({ id: `more${i}`, name: `more-${i}.txt`, content: Buffer.from(chart(`More ${i}`, "C ".repeat(i + 1))) });
    }
    drive.together = 0;
    await page.goto("/#/home");
    await page.reload();
    await expect(page.getByTestId("home-chart-more-11.txt")).toBeVisible({ timeout: 120_000 });
    expect(drive.together).toBeGreaterThan(1);
  });

  expect(drive.unexpected).toEqual([]);
  expect(errors).toEqual([]);
});
