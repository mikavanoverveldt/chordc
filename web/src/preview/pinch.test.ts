import { describe, expect, it, vi } from "vitest";
import { attachPinch, pinchOf } from "./pinch";

describe("pinch", () => {
  it("measures distance and midpoint from the origin", () => {
    expect(pinchOf({ x: 10, y: 20 }, { x: 40, y: 60 }, { x: 5, y: 10 })).toEqual({
      distance: 50,
      centre: { x: 20, y: 30 },
    });
  });

  it("reports the scale and commits when a finger lifts", () => {
    const node = document.createElement("div");
    const move = vi.fn();
    const commit = vi.fn();
    const detach = attachPinch(node, { move, commit });
    const send = (type: string, ...xs: number[]) => {
      const event = new Event(type, { cancelable: true });
      Object.defineProperty(event, "touches", { value: xs.map((x) => ({ clientX: x, clientY: 0 })) });
      node.dispatchEvent(event);
    };
    send("touchstart", 0, 100);
    send("touchmove", 0, 200);
    send("touchend", 0);
    expect(move).toHaveBeenCalledWith(2, { x: 100, y: 0 });
    expect(commit).toHaveBeenCalledWith(2, { x: 100, y: 0 });
    detach();
    expect(node.style.touchAction).toBeFalsy();
  });
});
