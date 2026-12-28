/** The viewer numbers a set's songs by their place in the set, not in the list shown. */
import { render } from "@testing-library/react";
import { SongList } from "./SongList";

it("keeps set numbers when only some songs are listed", () => {
  const chart = { path: "b.txt", name: "b.txt", title: "B", artist: "", key: "" } as never;
  const { container } = render(
    <SongList
      set={{ label: "Gig", compilation: "1", order: ["a.txt", "b.txt"], charts: [chart] }}
      path="b.txt" onSelect={() => {}} onBack={() => {}} toggle={null}
    />,
  );
  expect(container.querySelector(".viewer-row-number")).toHaveTextContent("2");
});
