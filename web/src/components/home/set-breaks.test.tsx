import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { LibraryChart } from "../../api/types";
import { inRunningOrder, nextBreakName, stepBreak } from "../../lib/setBreaks";
import { SongList } from "../../viewer/SongList";

const chart = (path: string) =>
  ({ path, name: path, title: path[0].toUpperCase(), artist: "", key: "" }) as LibraryChart;

describe("set breaks", () => {
  it("moves a break one song at a time and stops at the ends", () => {
    const breaks = [{ name: "Set 2", before: "c" }];
    const order = ["a", "b", "c"];
    expect(stepBreak(breaks, 0, 1, order)).toEqual([{ name: "Set 2", before: null }]);
    expect(stepBreak(breaks, 0, -1, order)).toEqual([{ name: "Set 2", before: "b" }]);
    expect(stepBreak([{ name: "x", before: "a" }], 0, -1, order)[0].before).toBe("a");
    expect(nextBreakName(breaks)).toBe("Set 3");
    expect(inRunningOrder([chart("a"), chart("b")], ["b", "a"]).map((c) => c.path)).toEqual(["b", "a"]);
  });

  it("shows the breaks between songs in the viewer list, where they are not songs", () => {
    render(
      <SongList
        set={{
          label: "Gig",
          compilation: "1",
          charts: [chart("a"), chart("b")],
          breaks: [{ name: "Set 2", before: "b" }, { name: "Encore", before: null }],
        }}
        path="a"
        onSelect={vi.fn()}
        onBack={vi.fn()}
        toggle={null}
      />,
    );
    const texts = screen.getAllByRole("listitem").map((node) => node.textContent);
    expect(texts).toEqual(["1A", "Set 2", "2B", "Encore"]);   // songs of a set are numbered
    expect(screen.getAllByRole("button", { name: /^[12] ?[AB]$/ })).toHaveLength(2);
  });
});
