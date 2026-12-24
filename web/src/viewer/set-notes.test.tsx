import { render, screen } from "@testing-library/react";
import { SongList } from "./SongList";

it("shows a song's note under its title, and only for that song", () => {
  const chart = (title: string) =>
    ({ path: `${title}.txt`, name: `${title}.txt`, title, artist: "Ann", key: "G" }) as never;
  render(
    <SongList
      set={{ label: "Gig", charts: [chart("One"), chart("Two")], notes: { "One.txt": "Sara sings" } }}
      path="One.txt"
      onSelect={() => {}}
      onBack={() => {}}
      toggle={null}
    />,
  );
  expect(screen.getByRole("button", { name: /One/ })).toHaveTextContent("OneNote: Sara singsAnn");
  expect(screen.getByRole("button", { name: /Two/ })).not.toHaveTextContent("Note:");
});
