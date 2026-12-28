/** A strip of the chart's section titles; picking one scrolls the sheet there and flashes it. */
import type { RefObject } from "react";
import type { SheetSection } from "../api/types";
import { jumped } from "./HalfPageTurns";

/** Space left above the title it lands on, in CSS pixels. */
const ABOVE = 8;

export function SectionChips({
  sections,
  scroller,
  scale,
}: {
  sections: SheetSection[] | undefined;
  scroller: RefObject<HTMLDivElement | null>;
  /** CSS pixels per PDF point. */
  scale: number;
}) {
  if (!sections || sections.length < 2) return null;

  const jump = ({ page, top, bottom }: SheetSection) => {
    const node = scroller.current;
    const pages = node?.querySelectorAll<HTMLElement>(".sheet-page");
    const target = pages?.[page];
    if (!node || !pages || !target) return;
    jumped();
    // Side by side, a pair that fits stays whole.
    const whole = node.querySelector(".is-spread") && target.offsetHeight <= node.clientHeight;
    node.scrollTop = target.offsetTop - pages[0].offsetTop + (whole ? 0 : top * scale - ABOVE);
    node.querySelector(".sheet-flash")?.remove();
    const flash = document.createElement("div");
    flash.className = "sheet-flash";
    flash.setAttribute("aria-hidden", "true");
    flash.style.top = `${top * scale}px`;
    flash.style.height = `${(bottom - top) * scale}px`;
    flash.onanimationend = () => flash.remove();
    target.append(flash);
  };

  return (
    <nav className="viewer-sections" aria-label="Sections">
      {sections.map((section, number) => (
        <button
          key={number}
          type="button"
          className="button"
          title={`Jump to ${section.title}`}
          onClick={() => jump(section)}
        >
          <span>{section.title}</span>
        </button>
      ))}
    </nav>
  );
}
