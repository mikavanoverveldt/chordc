import { render } from "@testing-library/react";
import { BothKeys, instrumentItem } from "./myInstrument";
import { viewItems } from "./viewMenu";
import { applyViewOptions, setViewOption } from "./viewOptions";

beforeEach(() => window.localStorage.clear());

it("is in the View menu and asks the compiler for the instrument's part", () => {
  expect(viewItems).toContain(instrumentItem);
  expect(applyViewOptions([instrumentItem], { transpose: 1 })).toEqual({ transpose: 1 });
  setViewOption("instrument", "Eb");
  expect(applyViewOptions([instrumentItem], { transpose: 1 })).toEqual({ transpose: 1, instrument: "Eb" });
  setViewOption("instrument", "kazoo");
  expect(applyViewOptions([instrumentItem], {})).toEqual({});
});

it("names both keys", () => {
  const { container } = render(<BothKeys concert="Bb" written="F#m" />);
  expect(container.textContent).toBe("Concert B♭ – your → F♯m");
});
