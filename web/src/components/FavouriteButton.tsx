import { api } from "../api/client";
import { StarIcon } from "./icons";

export const setFavourites = (paths: string[], on: boolean) =>
  api.updateCompilation({ id: "favourites", [on ? "add" : "remove"]: paths });

/** A chart's star. Inside a library row, its clicks, keys and drags are not the row's. */
export function FavouriteButton({
  title,
  on,
  className,
  onToggle,
}: {
  title: string;
  on: boolean;
  className: string;
  onToggle: (on: boolean) => void;
}) {
  return (
    <button
      type="button"
      className={`favourite ${className}`}
      aria-label={`Favourite ${title}`}
      aria-pressed={on}
      title={on ? "Remove from favourites" : "Add to favourites"}
      draggable
      onDragStart={(event) => {
        event.preventDefault();
        event.stopPropagation();
      }}
      onClick={(event) => {
        event.stopPropagation();
        onToggle(!on);
      }}
      onDoubleClick={(event) => event.stopPropagation()}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") event.stopPropagation();
      }}
    >
      <StarIcon filled={on} />
    </button>
  );
}
