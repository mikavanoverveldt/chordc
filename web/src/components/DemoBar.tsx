import { useEditor } from "../app/store";
import { DEMOS, demoIndex } from "../lib/demos";
import { ChevronLeftIcon, ChevronRightIcon } from "./icons";

/** From one demo sheet to the next, while the open tab is one that was never saved. */
export function DemoBar() {
  const editor = useEditor();
  const index = demoIndex(editor.activeTab);
  if (index < 0) return null;
  const next = DEMOS[index + 1];
  const step = (to: number) => {
    // The preview keeps its scroll position across tabs; a demo starts on page 1.
    const sheet = document.querySelector(".preview-scroll");
    if (sheet) sheet.scrollTop = 0;
    editor.openDemo(DEMOS[to], true);
  };
  return (
    <nav className="demo-bar" aria-label="Demo sheets" data-testid="demo-bar">
      <button type="button" className="button" aria-label="Previous demo" disabled={index === 0} onClick={() => step(index - 1)}>
        <ChevronLeftIcon />
        <span className="demo-bar-previous">Previous</span>
      </button>
      <button type="button" className="button demo-bar-list" title="All demo sheets" onClick={() => editor.setDemosOpen(true)}>
        <span>Demo {index + 1} of {DEMOS.length}: {DEMOS[index].title}</span>
      </button>
      {next ? (
        <button type="button" className="button demo-bar-next" title={`Next: ${next.title}`} onClick={() => step(index + 1)}>
          <span>Next: {next.title}</span>
          <ChevronRightIcon />
        </button>
      ) : (
        <button type="button" className="button demo-bar-next" onClick={() => editor.setNewChartOpen(true)}>
          <span>New chart</span>
        </button>
      )}
    </nav>
  );
}
