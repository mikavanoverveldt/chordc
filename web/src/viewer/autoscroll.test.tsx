import { act, fireEvent, render, screen } from "@testing-library/react";
import { Autoscroll, AUTOSCROLL_EVENT, parseDuration } from "./Autoscroll";
import type { ViewContext } from "./viewOptions";

/** A sheet 1000px tall behind a 200px window: a 10 second song moves 100px a second. */
function sheet() {
  const node = document.createElement("div");
  let top = 0;
  Object.defineProperties(node, {
    scrollHeight: { value: 1000 },
    clientHeight: { value: 200 },
    scrollTop: { get: () => top, set: (next: number) => {
      top = Math.max(0, Math.min(800, next));
    } },
  });
  document.body.append(node);
  return node;
}

let node: HTMLDivElement;
const toast = vi.fn();
const view = (path: string) =>
  ({ path, song: { source: "---\nduration: 0:10\n---\nC G" }, scroller: { current: node }, toast }) as unknown as ViewContext;
const start = () => act(() => void window.dispatchEvent(new Event(AUTOSCROLL_EVENT)));
const run = (ms: number) => act(() => void vi.advanceTimersByTime(ms));
const press = (key: string) => fireEvent.keyDown(window, { key });

beforeEach(() => {
  vi.useFakeTimers();
  // jsdom's frames run on the real clock; these run on the faked one.
  vi.stubGlobal("requestAnimationFrame", (draw: FrameRequestCallback) => setTimeout(() => draw(Date.now()), 16));
  vi.stubGlobal("cancelAnimationFrame", clearTimeout);
  window.localStorage.clear();
  node = sheet();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  node.remove();
});

it("reads m:ss and nothing else", () => {
  expect(parseDuration("3:45")).toBe(225);
  expect(["", "225", "3:75", "0:00", "soon"].map(parseDuration)).toEqual([null, null, null, null, null]);
});

it("waits for the reading line, scrolls at the song's pace, pauses and follows a manual scroll", () => {
  render(<Autoscroll {...view("a")} />);
  start();
  run(500);
  expect(node.scrollTop).toBe(0); // the first 70px of the song are above the reading line
  run(1500);
  expect(node.scrollTop).toBeGreaterThan(110);
  expect(node.scrollTop).toBeLessThan(140);
  press(" ");
  const paused = node.scrollTop;
  run(1000);
  expect(node.scrollTop).toBe(paused);
  fireEvent.click(node); // a tap resumes
  run(100);
  node.scrollTop = 500;
  run(1000);
  expect(screen.getByRole("button", { name: "Pause" })).toBeInTheDocument();
  expect(node.scrollTop).toBeGreaterThan(550);
  expect(node.scrollTop).toBeLessThan(600);
  run(5000);
  expect(node.scrollTop).toBe(800);
  expect(screen.getByRole("button", { name: "Resume" })).toBeInTheDocument();
});

it("keeps the speed per song and stops on the next one", () => {
  const shown = render(<Autoscroll {...view("a")} />);
  press("]"); // nothing to adjust while off
  start();
  expect(screen.getByText("0:10")).toBeInTheDocument();
  press("[");
  press("[");
  expect(screen.getByText("0:12")).toBeInTheDocument();
  shown.rerender(<Autoscroll {...view("b")} />);
  expect(screen.queryByRole("group")).toBeNull();
  start();
  expect(screen.getByText("0:10")).toBeInTheDocument();
  shown.rerender(<Autoscroll {...view("a")} />);
  start();
  expect(screen.getByText("0:12")).toBeInTheDocument();
});
