import { api } from "../api/client";
import type { Compilation, LibraryChart } from "../api/types";
import { applyFrontMatter, parseFrontMatter } from "./frontmatter";
import { lyricMatch } from "./lyricSearch";
import { hasTag } from "./tags";
import type { Played } from "./recentlyPlayed";
import { fileStem, foldText } from "./utils";

export type LibraryFile = {
  path: string;
  name: string;
  folder: string;
  title?: string;
};

export type LibraryMove = { from: string; to: string };

export function libraryFileFromPath(path: string): LibraryFile {
  const name = path.split("/").pop() || path;
  const folder = path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
  return { path, name, folder, title: fileStem(name) };
}

export function copyPath(existing: Set<string>, folder: string, name: string): string {
  const extension = name.match(/\.[^.]+$/)?.[0] ?? "";
  const stem = fileStem(name);
  let copy = 1;
  let candidate = folder ? `${folder}/${stem} copy${extension}` : `${stem} copy${extension}`;
  while (existing.has(candidate)) {
    copy += 1;
    candidate = folder
      ? `${folder}/${stem} copy ${copy}${extension}`
      : `${stem} copy ${copy}${extension}`;
  }
  return candidate;
}

export async function moveLibraryFiles(
  files: LibraryFile[],
  folder: string,
): Promise<{ moves: LibraryMove[]; failures: string[] }> {
  const moves: LibraryMove[] = [];
  const failures: string[] = [];
  for (const file of files) {
    const nextPath = folder ? `${folder}/${file.name}` : file.name;
    if (nextPath === file.path) continue;
    try {
      const result = await api.rename(file.path, nextPath);
      moves.push({ from: file.path, to: result.path });
    } catch (failure) {
      failures.push(`${file.name}: ${(failure as Error).message}`);
    }
  }
  return { moves, failures };
}

export async function duplicateLibraryFiles(
  files: LibraryFile[],
  existingPaths: Set<string>,
): Promise<{ created: string[]; failures: string[] }> {
  const created: string[] = [];
  const failures: string[] = [];
  for (const file of files) {
    try {
      let { source } = await api.readFile(file.path);
      const path = copyPath(existingPaths, file.folder, file.name);
      // The list shows titles, so the copy's must differ too.
      const { title } = parseFrontMatter(source).fields;
      if (title) {
        const number = / copy (\d+)(\.[^./]+)?$/.exec(path)?.[1];
        source = applyFrontMatter(source, {
          title: `${title} (copy${number ? ` ${number}` : ""})`,
        });
      }
      await api.create(path, source);
      existingPaths.add(path);
      created.push(path);
    } catch (failure) {
      failures.push(`${file.name}: ${(failure as Error).message}`);
    }
  }
  return { created, failures };
}

export async function deleteLibraryFiles(
  files: LibraryFile[],
): Promise<{ deleted: string[]; trashIds: string[]; failures: string[] }> {
  const deleted: string[] = [];
  const trashIds: string[] = [];
  const failures: string[] = [];
  for (const file of files) {
    try {
      const result = await api.remove(file.path);
      deleted.push(file.path);
      if (result.trash_id) trashIds.push(result.trash_id);
    } catch (failure) {
      failures.push(`${file.name}: ${(failure as Error).message}`);
    }
  }
  return { deleted, trashIds, failures };
}

export async function restoreLibraryFiles(
  trashIds: string[],
): Promise<{ restored: string[]; failures: string[] }> {
  const restored: string[] = [];
  const failures: string[] = [];
  for (const trashId of trashIds) {
    try {
      const result = await api.restore(trashId);
      restored.push(...result.restored.map((item) => item.path));
    } catch (failure) {
      failures.push((failure as Error).message);
    }
  }
  return { restored, failures };
}

export function validateChartName(file: LibraryFile, wanted: string): string {
  const name = wanted.trim();
  if (!name) throw new Error("Enter a name.");
  if (name === "." || name === ".." || /[\\/]/.test(name)) {
    throw new Error("Use a file name without folders.");
  }
  const extension = file.name.match(/\.[^.]+$/)?.[0] ?? "";
  return extension && !name.toLowerCase().endsWith(extension.toLowerCase())
    ? `${name}${extension}`
    : name;
}

export async function renameLibraryFile(
  file: LibraryFile,
  wanted: string,
): Promise<string> {
  const name = validateChartName(file, wanted);
  const nextPath = file.folder ? `${file.folder}/${name}` : name;
  if (nextPath === file.path) return file.path;
  const result = await api.rename(file.path, nextPath);
  return result.path;
}

export type LibrarySection =
  | { kind: "all" | "favourites" | "recent" | "lyrics" }
  | { kind: "folder"; path: string }
  | { kind: "compilation"; id: string };

/** What the sidebar calls a section. */
export function sectionLabel(
  section: LibrarySection,
  folders: { path: string; name: string }[],
  compilations: Compilation[] = [],
): string {
  if (section.kind === "compilation") {
    return compilations.find((item) => item.id === section.id)?.name ?? "Compilation";
  }
  if (section.kind === "folder") {
    return folders.find((folder) => folder.path === section.path)?.name ?? section.path;
  }
  const names = { all: "All charts", favourites: "Favourites", recent: "Recent", lyrics: "Lyrics pages" };
  return names[section.kind];
}

/** "set" is a compilation's own running order. */
export type SortField = "set" | "title" | "key" | "pages" | "edited" | "played";
export type SortState = { field: SortField; direction: "asc" | "desc" };

/** Whether the query is in what a row shows or in its file name. */
export function namesMatch(chart: LibraryChart, query: string): boolean {
  const tags = chart.tags?.join(" ") ?? "";
  return foldText(`${chart.title} ${chart.artist} ${tags} ${chart.key} ${chart.path}`).includes(
    foldText(query.trim()),
  );
}

/**
 * The library rows for a section, key filter, search query and sort.
 * Charts found only by their words come after those found by name.
 */
export function visibleCharts(
  charts: LibraryChart[],
  recent: LibraryChart[],
  section: LibrarySection,
  keyFilter: string,
  query: string,
  sort: SortState,
  compilations: Compilation[] = [],
  played: Played = {},
  tag = "",
): LibraryChart[] {
  const byWords = new Set<LibraryChart>();
  const recentPaths = new Set(recent.map((item) => item.path));
  const members = new Map(
    (section.kind === "compilation"
      ? (compilations.find((item) => item.id === section.id)?.charts ?? [])
      : []
    ).map((path, index) => [path, index]),
  );
  const visible = charts.filter((chart) => {
    if (section.kind === "compilation" && !members.has(chart.path)) return false;
    if (section.kind === "favourites" && !chart.favourite) return false;
    if (section.kind === "recent" && !recentPaths.has(chart.path)) return false;
    if (section.kind === "lyrics" && !chart.lyrics) return false;
    if (section.kind === "folder" && chart.folder !== section.path) return false;
    if (keyFilter !== "any" && chart.key !== keyFilter) return false;
    if (tag && !hasTag(chart.tags, tag)) return false;
    if (namesMatch(chart, query)) return true;
    if (!lyricMatch(chart, query)) return false;
    byWords.add(chart);
    return true;
  });
  return visible.sort((left, right) => {
    const rank = Number(byWords.has(left)) - Number(byWords.has(right));
    if (rank !== 0) return rank;
    let primary = 0;
    if (sort.field === "set") primary = members.get(left.path)! - members.get(right.path)!;
    else if (sort.field === "title") primary = left.title.localeCompare(right.title);
    else if (sort.field === "key") primary = (left.key || "~").localeCompare(right.key || "~");
    else if (sort.field === "pages") primary = (left.pages || 0) - (right.pages || 0);
    else if (sort.field === "played") {
      // Never played counts as longest ago, so ascending lists the neglected songs first.
      primary = (played[left.path]?.at ?? 0) - (played[right.path]?.at ?? 0);
    } else primary = left.edited - right.edited;
    if (primary !== 0) return sort.direction === "asc" ? primary : -primary;
    return left.title.localeCompare(right.title);
  });
}
