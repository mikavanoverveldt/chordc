/** Set order and set breaks together: a song moved past a break changes set, and only it does. */
import { splitBreaks, withBreaks } from "../../lib/setBreaks";
import { dropOrder, stepOrder } from "./setOrder";

const order = ["a", "b", "c", "d"];
const breaks = [{ name: "Set 2", before: "c" }, { name: "Encore", before: null }];
const list = withBreaks(order, breaks);
const sets = (moved: string[]) => splitBreaks(moved, breaks);

it("moves the first song of a set up into the one before", () => {
  expect(sets(stepOrder(list, ["c"], -1))).toEqual({
    order,
    breaks: [{ name: "Set 2", before: "d" }, { name: "Encore", before: null }],
  });
});

it("reaches an empty last set, by stepping or dropping on its break", () => {
  const encore = { order, breaks: [{ name: "Set 2", before: "c" }, { name: "Encore", before: "d" }] };
  expect(sets(stepOrder(list, ["d"], 1))).toEqual(encore);
  expect(sets(dropOrder(list, ["d"], list[list.length - 1], true))).toEqual(encore);
});

it("drops a song on the side of the break it was dropped on", () => {
  expect(sets(dropOrder(list, ["a"], "c", false))).toEqual({
    order: ["b", "a", "c", "d"],
    breaks: [{ name: "Set 2", before: "a" }, { name: "Encore", before: null }],
  });
  expect(sets(dropOrder(list, ["a"], "b", true))).toEqual({
    order: ["b", "a", "c", "d"],
    breaks,
  });
});

it("leaves a set without breaks as it was", () => {
  expect(splitBreaks(withBreaks(order))).toEqual({ order, breaks: [] });
});
