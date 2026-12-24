/** `&drums half-time feel`: the player parts a chart names (SPEC 1.4a). */

const PART_LINE = /^\s*&(\p{L}[\p{L}\p{N}_-]*(?:,\p{L}[\p{L}\p{N}_-]*)*):?(?=\s|$)/gmu;

const label = (names: string) =>
  names.split(",").map(name => name.charAt(0).toUpperCase() + name.slice(1)).join(", ");

/** Choices for the Part menu; empty when the chart has no parts and none is set. */
export function partChoices(source: string, selected: string): [value: string, label: string][] {
  const names = new Set<string>();
  for (const match of source.matchAll(PART_LINE)) {
    for (const name of match[1].split(",")) names.add(name.toLowerCase());
  }
  if (!names.size && !selected) return [];
  if (selected) names.add(selected);
  names.delete("all"); // offered once, last
  return [["", "None"], ...[...names].map((name): [string, string] => [name, label(name)]), ["all", "All parts"]];
}
