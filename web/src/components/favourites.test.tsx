import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { LibraryChart } from "../api/types";
import { visibleCharts } from "../lib/libraryOps";
import { FavouriteButton } from "./FavouriteButton";

const chart = (title: string, favourite?: boolean) =>
  ({ path: `${title}.txt`, title, artist: "", key: "", folder: "", edited: 0, favourite }) as LibraryChart;

describe("favourites", () => {
  it("filters the library to the starred charts", () => {
    const rows = visibleCharts(
      [chart("One", true), chart("Two")],
      [],
      { kind: "favourites" },
      "any",
      "",
      { field: "title", direction: "asc" },
    );
    expect(rows.map((row) => row.title)).toEqual(["One"]);
  });

  it("toggles without opening or selecting its row", () => {
    const row = vi.fn();
    const toggle = vi.fn();
    render(
      <div onClick={row} onDoubleClick={row} onKeyDown={row}>
        <FavouriteButton title="One" on={false} className="" onToggle={toggle} />
      </div>,
    );
    const star = screen.getByRole("button", { name: "Favourite One", pressed: false });
    fireEvent.click(star);
    fireEvent.doubleClick(star);
    fireEvent.keyDown(star, { key: "Enter" });
    expect(toggle).toHaveBeenCalledWith(true);
    expect(row).not.toHaveBeenCalled();
  });
});
