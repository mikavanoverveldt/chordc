/** The key name as a pitch pipe: press for the chord or starting note, hold for a drone. */
import { useEffect, useState, type ReactNode } from "react";
import { useLongPress } from "../components/home/parts";
import { audioContext, chordNotes, playChord, stopAll } from "../lib/audio";
import { prettyKey } from "./SongList";
import { STAGE_LOCK } from "./StageLock";

/** A steady, soft tone until the returned function is called. */
function drone(notes: number[]) {
  const ctx = audioContext();
  if (!ctx) return;
  const gain = ctx.createGain();
  gain.gain.setValueAtTime(0, ctx.currentTime);
  gain.gain.linearRampToValueAtTime(0.09, ctx.currentTime + 0.15);
  gain.connect(ctx.destination);
  const oscillators = notes.map((note) => {
    const oscillator = ctx.createOscillator();
    oscillator.type = "triangle";
    oscillator.frequency.value = 440 * 2 ** ((note - 69) / 12);
    oscillator.connect(gain);
    oscillator.start();
    return oscillator;
  });
  return () => {
    gain.gain.cancelScheduledValues(ctx.currentTime);
    gain.gain.setTargetAtTime(0, ctx.currentTime, 0.05);
    oscillators.forEach((oscillator) => oscillator.stop(ctx.currentTime + 0.4));
    oscillators[0].onended = () => gain.disconnect();
  };
}

/** Give it `key={path}`: a new song starts silent. */
export function PitchPipe({
  metadata,
  shownKey,
  children,
}: {
  metadata: Record<string, string> | undefined;
  shownKey: string;
  children: ReactNode;
}) {
  const [droning, setDroning] = useState(false);
  const longPress = useLongPress();
  const start = Number(metadata?.start_midi) || 0;
  const tonic = chordNotes(metadata?.tonic ?? "");
  const chord = start ? [start] : tonic;
  // Root and fifth, an octave above the chord's bass so that a phone can sound it.
  const held = start ? [start] : tonic.length ? [tonic[0] + 12, tonic[0] + 19] : [];
  const tuning = held.join(" ");

  // A key change while droning retunes it.
  useEffect(
    () => (droning && tuning ? drone(tuning.split(" ").map(Number)) : undefined),
    [droning, tuning],
  );
  useEffect(() => stopAll, []);
  // Full screen hides this button: a drone would have no way to stop.
  useEffect(() => {
    const silence = () => setDroning(false);
    window.addEventListener(STAGE_LOCK, silence);
    return () => window.removeEventListener(STAGE_LOCK, silence);
  }, []);

  if (!chord.length) return <>{children}</>;

  const toggle = () => {
    stopAll();
    setDroning((on) => !on);
  };
  const press = longPress(toggle);
  const what = start
    ? `starting note ${prettyKey(metadata?.start_name ?? "")}`
    : "key chord";
  const label = `${shownKey ? `Key ${prettyKey(shownKey)}: ` : ""}${droning ? "stop the drone" : `play the ${what}`}`;
  return (
    <button
      type="button"
      className="viewer-pitch"
      aria-label={label}
      aria-pressed={droning}
      aria-keyshortcuts="Shift+Enter"
      title={droning ? "Stop the drone" : `Play the ${what} (hold or Shift+click for a drone)`}
      {...press}
      onPointerUp={() => {
        // Touch browsers only let sound start once the finger lifts.
        audioContext();
        press.onPointerUp();
      }}
      onClick={(event) => {
        if (droning || event.shiftKey) return toggle();
        stopAll();
        playChord(chord, 0, 2);
      }}
    >
      {children}
    </button>
  );
}
