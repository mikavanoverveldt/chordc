/** Tap a chord on the sheet: its shape for guitar, ukulele or mandolin, and its notes. */
import { useEffect, useLayoutEffect, useRef, useState, type MouseEvent } from "react";
import type { ChordInfo, SheetChords } from "../api/types";
import { useBackClose } from "../lib/backClose";

const INSTRUMENT_KEY = "chordc.viewer.instrument";
const NAMES: Record<string, string> = {
  guitar: "Guitar",
  ukulele: "Ukulele",
  mandolin: "Mandolin",
  dadgad: "DADGAD",
  bass: "Bass",
  bass5: "5-string bass",
};
const MARGIN = 8;

const stored = () => {
  try {
    return window.localStorage.getItem(INSTRUMENT_KEY);
  } catch {
    return null;
  }
};

type Open = { spot: number; button: HTMLElement; keyboard: boolean };

/**
 * `spots(page)` goes over that page, `popover` anywhere that does not scroll.
 * The popover closes when `placing` changes: the sheet moved under it.
 */
export function useChordShapes(
  data: SheetChords | undefined,
  page: { width: number; height: number },
  placing: string,
) {
  const [open, setOpen] = useState<Open | null>(null);
  const [picked, setPicked] = useState(stored);
  const close = () => setOpen(null);
  useBackClose(open !== null, close);
  useEffect(close, [data, placing]);

  const spot = open && data?.spots[open.spot];
  const chord = spot ? data.chords[spot.chord] : null;

  const pick = (instrument: string) => {
    setPicked(instrument);
    try {
      window.localStorage.setItem(INSTRUMENT_KEY, instrument);
    } catch {
      /* private mode: remembered for this visit only */
    }
  };

  const spots = (number: number) => {
    const seen = new Set<number>();
    return data?.spots.map((at, index) => {
      // One Tab stop per chord, not one per time it is played.
      const again = seen.has(at.chord);
      seen.add(at.chord);
      if (at.page !== number) return null;
      return (
        <button
          key={index}
          type="button"
          className="chord-spot"
          tabIndex={again ? -1 : 0}
          aria-label={`${data.chords[at.chord].name} chord shape`}
          aria-haspopup="dialog"
          aria-expanded={open?.spot === index}
          style={{
            left: `${((at.x + at.w / 2) / page.width) * 100}%`,
            top: `${((at.y + at.h / 2) / page.height) * 100}%`,
            width: `${(at.w / page.width) * 100}%`,
            height: `${(at.h / page.height) * 100}%`,
          }}
          onClick={(event: MouseEvent<HTMLButtonElement>) =>
            setOpen(
              open?.spot === index
                ? null
                : // A click made by Enter or Space counts no mouse presses.
                  { spot: index, button: event.currentTarget, keyboard: event.detail === 0 },
            )
          }
        />
      );
    });
  };

  // A DADGAD chart shows its own tuning until a ukulele or mandolin player says otherwise.
  const own = data?.instrument ?? "guitar";
  const usable = picked && chord && picked in chord.shapes && !(own === "dadgad" && picked === "guitar");
  const popover = open && chord && (
    <ChordPopover
      chord={chord}
      instrument={usable ? picked : own}
      onPick={pick}
      open={open}
      onClose={close}
    />
  );

  return { spots, popover };
}

function ChordPopover({
  chord,
  instrument,
  onPick,
  open,
  onClose,
}: {
  chord: ChordInfo;
  instrument: string;
  onPick: (instrument: string) => void;
  open: Open;
  onClose: () => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const shape = chord.shapes[instrument];

  // Above the chord, where the hand does not cover it; below if there is no room.
  useLayoutEffect(() => {
    const node = box.current!;
    const at = open.button.getBoundingClientRect();
    const { offsetWidth: width, offsetHeight: height } = node;
    const left = Math.min(at.left + at.width / 2 - width / 2, window.innerWidth - width - MARGIN);
    const above = at.top - height - MARGIN;
    const top = above >= MARGIN ? above : Math.min(at.bottom + MARGIN, window.innerHeight - height - MARGIN);
    node.style.left = `${Math.max(MARGIN, left)}px`;
    node.style.top = `${Math.max(MARGIN, top)}px`;
  });

  useEffect(() => {
    if (open.keyboard) box.current?.querySelector<HTMLElement>('[aria-pressed="true"]')?.focus();
  }, [open]);

  useEffect(() => {
    const outside = (event: Event) => {
      const target = event.target as Element;
      // A chord's own button toggles or moves the popover itself.
      if (!box.current?.contains(target) && !target.closest?.(".chord-spot")) onClose();
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      if (box.current?.contains(document.activeElement)) open.button.focus();
      onClose();
    };
    const scrolled = (event: Event) => {
      if (!box.current?.contains(event.target as Node)) onClose();
    };
    document.addEventListener("pointerdown", outside);
    // Something else took the keyboard, such as the song switcher.
    document.addEventListener("focusin", outside);
    document.addEventListener("keydown", escape);
    window.addEventListener("scroll", scrolled, true);
    window.addEventListener("resize", onClose);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
      document.removeEventListener("keydown", escape);
      window.removeEventListener("scroll", scrolled, true);
      window.removeEventListener("resize", onClose);
    };
  });

  return (
    <div ref={box} className="chord-popover" role="dialog" aria-label={`${chord.name} chord`}>
      <h2>{chord.name}</h2>
      <p>
        <span className="sr-only">Notes: </span>
        {chord.notes.join(" ")}
      </p>
      {chord.bass && <p className="chord-popover-small">{chord.bass} in the bass</p>}
      {chord.sounds && (
        <p className="chord-popover-small">
          Capo {chord.sounds.capo}: sounds {chord.sounds.name} ({chord.sounds.notes.join(" ")})
        </p>
      )}
      {shape ? (
        <>
          <div
            role="img"
            aria-label={`${NAMES[instrument]} frets, low string first: ${[...shape.frets].map((fret) => (fret === "x" ? fret : parseInt(fret, 16))).join(" ")}`}
            dangerouslySetInnerHTML={{ __html: shape.svg }}
          />
          {shape.of && <p className="chord-popover-small">Shape of {shape.of}</p>}
        </>
      ) : (
        <p className="chord-popover-small">No {NAMES[instrument]} shape for this chord</p>
      )}
      <div className="chord-popover-instruments" role="group" aria-label="Instrument">
        {Object.keys(chord.shapes).map((name) => (
          <button key={name} type="button" aria-pressed={name === instrument} onClick={() => onPick(name)}>
            {NAMES[name]}
          </button>
        ))}
      </div>
    </div>
  );
}
