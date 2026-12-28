import { useEditor } from "../app/store";
import { DEMOS, type Demo } from "../lib/demos";
import { Modal } from "./Modal";

/** The demo sheets: one opens as an unsaved tab. */
export function DemoDialog() {
  const editor = useEditor();
  if (!editor.demosOpen) return null;
  const close = () => editor.setDemosOpen(false);
  const open = (demo: Demo) => {
    close();
    // The dialog also opens over the library.
    if (editor.openDemo(demo)) window.location.hash = "#/editor";
  };
  return (
    <Modal title="Demo sheets" onClose={close} testId="demo-dialog">
      <p>These show everything chordc can do. Nothing is added to your library until you save.</p>
      <div className="conflict-choices">
        {DEMOS.map((demo, index) => (
          <button key={demo.title} type="button" className="button" onClick={() => open(demo)}>
            {index + 1}. {demo.title}
            <span>{demo.kicker}</span>
          </button>
        ))}
      </div>
    </Modal>
  );
}
