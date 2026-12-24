/** One small button per `keys:` singer; pressing the pressed one goes back. */
import type { CompileResult } from "../api/types";
import { prettyKey } from "./SongList";

export function SingerKeys({ singers, picked, disabled, onPick }: {
  singers: CompileResult["metadata"]["singers"];
  picked: string;
  disabled: boolean;
  onPick: (key: string) => void;
}) {
  if (!singers?.length) return null;
  return (
    <span className="viewer-singers" role="group" aria-label="Singer keys">
      {singers.map(({ name, key }, index) => (
        <button
          key={index}
          type="button"
          className="button"
          aria-label={`${name}, key ${prettyKey(key)}`}
          aria-pressed={key === picked}
          disabled={disabled}
          title={disabled ? "Nashville numbers do not change with the key" : `Show in ${name}’s key`}
          onClick={() => onPick(key === picked ? "" : key)}
        >
          {name} <strong>{prettyKey(key)}</strong>
        </button>
      ))}
    </span>
  );
}
