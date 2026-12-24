import { useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { parseRoute } from "../app/route";
import { NEW_CHART, useEditor } from "../app/store";
import { applyFrontMatter } from "../lib/frontmatter";
import { useTouch } from "../lib/touch";
import { titleStem } from "../lib/utils";
import { homeFolder } from "./HomeScreen";
import { Modal } from "./Modal";

function NewChartForm({ onClose }: { onClose: () => void }) {
  const editor = useEditor();
  const [title, setTitle] = useState("");
  const [artist, setArtist] = useState("");
  const touch = useTouch();
  const artistRef = useRef<HTMLInputElement | null>(null);

  const submit = () => {
    const cleanTitle = title.trim();
    const source = applyFrontMatter(NEW_CHART, {
      title: cleanTitle || "Untitled Chart",
      // An empty value would remove the line.
      ...(artist.trim() && { artist }),
    });
    const name = `${titleStem(cleanTitle) || "Untitled Chart"}.txt`;
    // Asked from the sidebar, or else the folder the library is showing.
    const asked = typeof editor.newChartOpen === "object" ? editor.newChartOpen.folder : null;
    const folder = asked ?? (parseRoute(window.location.hash).screen === "home" ? homeFolder() : "");
    onClose();
    editor.newTab(source, name, folder);
    window.location.hash = "#/editor"; // the dialog also opens over the library
  };

  return (
    <Modal
      title="New chart"
      onClose={onClose}
      testId="new-chart-dialog"
      initialFocus='[data-autofocus="new-chart"]'
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <label className="form-field">
          <span>Title</span>
          <input
            data-autofocus="new-chart"
            value={title}
            placeholder="Untitled Chart"
            onChange={(event) => setTitle(event.target.value)}
            {...(touch && {
              enterKeyHint: "next" as const,
              autoCapitalize: "words",
              // The keyboard says Next, so Enter must not create the chart yet.
              onKeyDown: (event: KeyboardEvent) => {
                if (event.key !== "Enter") return;
                event.preventDefault();
                artistRef.current?.focus();
              },
            })}
          />
        </label>
        <label className="form-field">
          <span>Artist</span>
          <input
            ref={artistRef}
            value={artist}
            onChange={(event) => setArtist(event.target.value)}
            {...(touch && { enterKeyHint: "go" as const, autoCapitalize: "words" })}
          />
        </label>
        <div className="modal-actions">
          <button type="button" className="button" onClick={onClose}>Cancel</button>
          <button type="submit" className="button primary">Create</button>
        </div>
      </form>
    </Modal>
  );
}

/** Asks for title and artist, then creates the chart and opens it. */
export function NewChartDialog() {
  const editor = useEditor();
  if (!editor.newChartOpen) return null;
  return <NewChartForm onClose={() => editor.setNewChartOpen(false)} />;
}
