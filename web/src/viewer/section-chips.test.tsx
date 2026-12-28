import { fireEvent, render, screen } from "@testing-library/react";
import { SectionChips } from "./SectionChips";

const at = (page: number, title: string, top: number) => ({ page, title, top, bottom: top + 12 });

/** Two pages, 600px apart, in a scroller. */
function sheet() {
  const node = document.createElement("div");
  for (const offsetTop of [8, 608]) {
    const page = document.createElement("div");
    page.className = "sheet-page";
    Object.defineProperty(page, "offsetTop", { value: offsetTop });
    node.append(page);
  }
  return node;
}

it("is not there for fewer than two sections", () => {
  const scroller = { current: null };
  const { container, rerender } = render(<SectionChips sections={undefined} scroller={scroller} scale={1} />);
  expect(container).toBeEmptyDOMElement();
  rerender(<SectionChips sections={[at(0, "Verse", 50)]} scroller={scroller} scale={1} />);
  expect(container).toBeEmptyDOMElement();
});

it("scrolls to a section on a later page and flashes only that one", () => {
  const node = sheet();
  render(<SectionChips sections={[at(0, "Verse", 50), at(1, "Bridge", 100)]} scroller={{ current: node }} scale={2} />);
  fireEvent.click(screen.getByRole("button", { name: "Verse" }));
  fireEvent.click(screen.getByRole("button", { name: "Bridge" }));
  expect(node.scrollTop).toBe(600 + 200 - 8);
  const flashes = node.querySelectorAll<HTMLElement>(".sheet-flash");
  expect(flashes).toHaveLength(1);
  expect(flashes[0].parentElement).toBe(node.children[1]);
  expect(flashes[0].style.top).toBe("200px");
  expect(flashes[0].style.height).toBe("24px");
});
