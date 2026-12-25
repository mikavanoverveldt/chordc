import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { ExportMenu } from "./ExportMenu";

vi.mock("../app/store", () => ({ useEditor: () => ({ activeTab: null }) }));

it("offers MIDI with and without a click", () => {
  const onExport = vi.fn();
  render(<ExportMenu onExport={onExport} />);
  for (const name of ["MIDI", "MIDI with click"]) {
    fireEvent.click(screen.getByRole("button", { name: "Export" }));
    fireEvent.click(screen.getByRole("menuitem", { name }));
  }
  expect(onExport.mock.calls).toEqual([["midi"], ["midi-click"]]);
});
