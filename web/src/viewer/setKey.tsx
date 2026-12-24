/** A key per song per set: kept with the compilation, the chart file untouched. */
import { useState } from "react";
import { api } from "../api/client";
import type { LibraryChart, OptionValues, SetKey } from "../api/types";
import { useEditor } from "../app/store";
import { errorMessage } from "../app/toasts";
import { BookIcon } from "../components/icons";
import { prettyKey, songTitle } from "./SongList";
import type { SongSet } from "./types";

export const signed = (shift: number) =>
  shift > 0 ? `+${shift}` : shift < 0 ? `−${-shift}` : "0";

/** A song's options in the key a set keeps for it, whatever its own say. */
export function inSetKey(options: OptionValues, kept?: SetKey): OptionValues {
  if (!kept) return options;
  const { key: _key, transpose: _transpose, ...rest } = options;
  return { ...rest, ...kept };
}

/** A chart as a set lists it: under the set's key, or back under its own. */
export function keyedChart(chart: LibraryChart, kept?: SetKey | null): LibraryChart {
  const { setKey, ownKey = chart.key, ...plain } = chart;
  if (!kept) return setKey ? { ...plain, key: ownKey } : chart;
  return { ...plain, key: kept.key ?? signed(kept.transpose ?? 0), setKey: kept, ownKey };
}

export const withSetKeys = (charts: LibraryChart[], keys?: Record<string, SetKey>) =>
  keys ? charts.map((chart) => (keys[chart.path] ? keyedChart(chart, keys[chart.path]) : chart)) : charts;

/** Marks a listed key that is the set's rather than the chart's. */
export const setKeyMark = (chart: LibraryChart) =>
  chart.setKey && {
    "data-set-key": true,
    title: chart.ownKey
      ? `Kept for this set (the chart is in ${prettyKey(chart.ownKey)})`
      : "Kept for this set",
  };

/** Offers to keep a changed key for the set, and shows one that is kept. */
export function KeepKey({
  set,
  chart,
  shift,
  source,
  options,
  disabled,
  onKept,
}: {
  set: SongSet;
  chart?: LibraryChart;
  shift: number;
  source: string;
  /** What the sheet on screen is made with. */
  options: OptionValues;
  disabled: boolean;
  onKept?: (path: string, kept: SetKey | null) => void;
}) {
  const { toast } = useEditor();
  const [busy, setBusy] = useState(false);
  const id = set.compilation;
  if (!id || !chart || (!shift && !chart.setKey)) return null;
  const { path, setKey: before } = chart;
  const kept = !shift && !!before;

  /** `wanted` is what to show the source in; without it the chart's own key is used. */
  const save = async (wanted?: OptionValues) => {
    const answer = await api.keepKey({ id, path, ...(wanted && { source, options: wanted }) });
    onKept?.(path, answer.kept);
    return answer.kept;
  };
  const undo = async () => {
    try {
      await save(before && inSetKey(options, before));
    } catch (failure) {
      toast("Could not undo: " + errorMessage(failure), "error");
    }
  };
  const press = async () => {
    setBusy(true);
    try {
      const now = await save(kept ? undefined : options);
      toast(
        now
          ? `Kept ${now.key ? prettyKey(now.key) : signed(now.transpose ?? 0)} for ${songTitle(chart)} in ${set.label}`
          : `${songTitle(chart)} is back in its own key in ${set.label}`,
        "success",
        { label: "Undo", run: () => void undo() },
      );
    } catch (failure) {
      toast("Could not keep the key: " + errorMessage(failure), "error");
    }
    setBusy(false);
  };

  const label = kept ? "Kept for this set. Use the song’s own key" : "Keep for this set";
  return (
    <button
      type="button"
      className={`button viewer-keep ${kept ? "is-kept" : ""}`}
      aria-label={label}
      title={label}
      disabled={busy || disabled}
      onClick={() => void press()}
    >
      <BookIcon />
      <span>
        {kept ? "Kept" : "Keep"}
        <span className="viewer-keep-rest"> for this set</span>
      </span>
    </button>
  );
}
