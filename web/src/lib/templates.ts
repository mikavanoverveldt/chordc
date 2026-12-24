/** New charts from a ready form or from a chart marked `template: yes`. */
import { api } from "../api/client";
import forms from "./chartForms.json";
import { applyFrontMatter } from "./frontmatter";

/** Written in C major or A minor, so no B or Bb needs a German spelling; `key` is the usual one. */
export const CHART_FORMS: { name: string; key: string; body: string[] }[] = forms;

const MAJOR_KEYS = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];
const MINOR_KEYS = ["Cm", "C#m", "Dm", "Ebm", "Em", "Fm", "F#m", "Gm", "G#m", "Am", "Bbm", "Bm"];

export const isMinorKey = (key: string) => /m(?!aj|ix)|-$/.test(key);

/** The keys on offer for a chart in `like`; German note reading calls B natural H. */
export function keyChoices(like: string, german: boolean): string[] {
  const keys = isMinorKey(like) ? MINOR_KEYS : MAJOR_KEYS;
  return german ? keys.map((key) => key.replace(/^B(?!b)/, "H")) : keys;
}

/** `applyFrontMatter`, below any comment lines that come before the block. */
export function editFrontMatter(source: string, updates: Record<string, string>): string {
  const lead = /^(?:[ \t]*(?:#.*)?\r?\n)*/.exec(source)![0];
  return lead + applyFrontMatter(source.slice(lead.length), updates);
}

export function formSource(name: string): string {
  const form = CHART_FORMS.find((item) => item.name === name)!;
  const home = isMinorKey(form.key) ? "Am" : "C";
  return `---\ntitle:\nkey: ${home}\n---\n\n${form.body.join("\n")}\n`;
}

/** The server's own transposition, so spellings match the rest of the app. */
export async function inKey(source: string, key: string, noteReading: unknown): Promise<string> {
  const { blob } = await api.blob("/api/export", {
    body: {
      source,
      format: "txt",
      filename: "form.txt",
      options: { key, ...(noteReading === "german" && { note_reading: "german" }) },
    },
  });
  return blob.text();
}
