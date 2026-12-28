import { openOverlay, replaceHash } from "./backClose";

const settle = () => new Promise((resolve) => setTimeout(resolve, 80));
const back = async () => {
  window.history.back();
  await settle();
};
/** An overlay that closes itself the way a component does. */
function overlay() {
  const state = { open: true, release: () => {} };
  state.release = openOverlay(() => {
    state.open = false;
    state.release();
  });
  return state;
}

beforeEach(async () => {
  window.location.hash = "#/home";
  await settle();
  window.location.hash = "#/editor";
  await settle();
});

test("back closes only the top overlay, then the next, then leaves", async () => {
  const drawer = overlay();
  const dialog = overlay();
  await back();
  expect([drawer.open, dialog.open]).toEqual([true, false]);
  await back();
  expect(drawer.open).toBe(false);
  expect(window.location.hash).toBe("#/editor");
  await back();
  expect(window.location.hash).toBe("#/home");
});

test("closing from the app leaves no entry behind", async () => {
  const first = overlay();
  const second = overlay();
  first.release();
  second.release();
  await settle();
  await back();
  expect(window.location.hash).toBe("#/home");
});

test("navigating while closing wins, and the dead entry is skipped", async () => {
  const dialog = overlay();
  dialog.release();
  window.location.hash = "#/view/a";
  await settle();
  expect(window.location.hash).toBe("#/view/a");
  await back();
  expect(window.location.hash).toBe("#/editor");
  await back();
  expect(window.location.hash).toBe("#/home");
});

test("an overlay that refuses to close stays guarded", async () => {
  let asked = 0;
  const release = openOverlay(() => asked++);
  for (const times of [1, 2]) {
    window.history.back();
    // Asked, and then guarded again: the entry is only pushed back a little later.
    await vi.waitFor(() => {
      expect(asked).toBe(times);
      expect(window.history.state?.backClose).toBeTruthy();
    });
  }
  expect(window.location.hash).toBe("#/editor");
  release();
  await settle();
});

test.each([true, false])("picking in an overlay replaces the screen (closes: %s)", async (closes) => {
  const list = overlay();
  replaceHash("#/view/b");
  if (closes) list.release();
  await settle();
  expect(window.location.hash).toBe("#/view/b");
  if (!closes) {
    await back();
    expect(list.open).toBe(false);
    expect(window.location.hash).toBe("#/view/b");
  }
  await back();
  expect(window.location.hash).toBe("#/home");
});
