import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { api } from "../api/client";
import type { LibraryChart } from "../api/types";
import { parseRoute } from "../app/route";
import { NEW_CHART, useEditor } from "../app/store";
import { CHART_FORMS, editFrontMatter, formSource, inKey, keyChoices } from "../lib/templates";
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
  // "" is the blank chart, else "form:<name>" or "mine:<path>".
  const [start, setStart] = useState("");
  const [picked, setPicked] = useState("");
  const [mine, setMine] = useState<LibraryChart[]>([]);
  const busy = useRef(false);
  const open = useRef(true);
  useEffect(() => {
    open.current = true;
    api.library().then(
      (library) => open.current && setMine(library.charts.filter((chart) => chart.template)),
      () => undefined, // the built-in forms still work
    );
    return () => {
      open.current = false;
    };
  }, []);
  const form = CHART_FORMS.find((item) => start === `form:${item.name}`);
  const own = mine.find((chart) => start === `mine:${chart.path}`);
  const noteReading = editor.preferences.chartDefaults.note_reading;
  const written = form?.key ?? own?.key ?? "";
  const keys = written ? keyChoices(written, noteReading === "german") : [];
  // A form starts in its usual key; a template as it is written.
  const key = picked || (form ? keys[keyChoices(form.key, false).indexOf(form.key)] : "");

  const submit = async () => {
    if (busy.current) return;
    busy.current = true;
    const cleanTitle = title.trim();
    let base = NEW_CHART;
    try {
      if (form) base = await inKey(formSource(form.name), key, noteReading);
      if (own) {
        const { source } = await api.readFile(own.path);
        base = key ? await inKey(source, key, noteReading) : source;
      }
    } catch (error) {
      busy.current = false;
      editor.toast(`Could not start the chart: ${(error as Error).message}`, "error");
      return;
    }
    // Cancelled while the chart was being transposed.
    if (!open.current) return;
    const source = editFrontMatter(base, {
      title: cleanTitle || "Untitled Chart",
      // An empty value would remove the line.
      ...(artist.trim() && { artist }),
      // The new chart is a song, with its own edit date.
      ...(own && { template: "", date: "" }),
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
          void submit();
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
        <label className="form-field">
          <span>Start from</span>
          <select
            value={start}
            onChange={(event) => {
              setStart(event.target.value);
              setPicked("");
            }}
          >
            <option value="">Blank chart</option>
            <optgroup label="Forms">
              {CHART_FORMS.map((item) => (
                <option key={item.name} value={`form:${item.name}`}>{item.name}</option>
              ))}
            </optgroup>
            {mine.length > 0 && (
              <optgroup label="My templates">
                {mine.map((chart) => (
                  <option key={chart.path} value={`mine:${chart.path}`}>{chart.title}</option>
                ))}
              </optgroup>
            )}
          </select>
        </label>
        {keys.length > 0 && (
          <label className="form-field">
            <span>Key</span>
            <select value={key} onChange={(event) => setPicked(event.target.value)}>
              {own && <option value="">As written ({own.key})</option>}
              {keys.map((name) => <option key={name} value={name}>{name}</option>)}
            </select>
          </label>
        )}
        <div className="modal-actions">
          <button type="button" className="button" onClick={onClose}>Cancel</button>
          <button type="submit" className="button primary">Create</button>
        </div>
      </form>
    </Modal>
  );
}

/** Asks for title, artist and a starting form, then creates the chart and opens it. */
export function NewChartDialog() {
  const editor = useEditor();
  if (!editor.newChartOpen) return null;
  return <NewChartForm onClose={() => editor.setNewChartOpen(false)} />;
}
