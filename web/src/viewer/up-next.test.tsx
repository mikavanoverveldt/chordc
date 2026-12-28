import { fireEvent, render, screen } from "@testing-library/react";
import { UpNext } from "./UpNext";

let sheetKey = "";
const useSong = vi.fn((path: string | null, _shift: number) => ({ key: path ? sheetKey : "" }));
vi.mock("./useSong", () => ({ useSong: (path: string | null, shift: number) => useSong(path, shift) }));

const chart = (title: string, extra: object) =>
  ({ path: `${title}.txt`, name: `${title}.txt`, title, key: "Eb", capo: null, ...extra }) as never;
const set = {
  label: "Friday",
  charts: [chart("One", {}), chart("Two", { capo: 1, tempo: "120" }), chart("Three", { key: "" })],
};
const view = (path: string, shifts?: Record<string, number>, ready = true) => {
  const onSelect = vi.fn();
  render(<UpNext set={set} path={path} shifts={shifts} ready={ready} onSelect={onSelect} />);
  return onSelect;
};

beforeEach(() => {
  sheetKey = "";
  useSong.mockClear();
});

it("says where we are and what is next, and opens it", () => {
  const onSelect = view("One.txt");
  const line = screen.getByRole("button");
  expect(line).toHaveTextContent(/^1 \/ 3· Next:Two\(E♭, 120, Capo 1\)$/);
  fireEvent.click(line);
  expect(onSelect).toHaveBeenCalledWith("Two.txt");
});

it("shows the key the next sheet is really in", () => {
  sheetKey = "D#";
  view("One.txt", { "Two.txt": 2 });
  expect(useSong).toHaveBeenLastCalledWith("Two.txt", 2);
  expect(screen.getByRole("button")).toHaveTextContent("(D♯, 120, Capo 1)");
});

it("leaves the next sheet alone until this one is done, and guesses no moved key", () => {
  view("One.txt", { "Two.txt": 2 }, false);
  expect(useSong).toHaveBeenLastCalledWith(null, 2);
  expect(screen.getByRole("button")).toHaveTextContent("(120, Capo 1)");
});

it("drops empty details and ends the set on the last song", () => {
  view("Two.txt");
  expect(screen.getByRole("button")).toHaveTextContent(/Next:Three$/);
  view("Three.txt");
  expect(screen.getByText("· Last song")).toBeInTheDocument();
  expect(screen.getByText("3 / 3")).toBeInTheDocument();
});

it("names a set break that comes before the next song", () => {
  const breaks = [{ name: "Break", before: "Two.txt" }, { name: "Encore", before: "Three.txt" }];
  render(<UpNext set={{ ...set, breaks }} path="One.txt" ready onSelect={vi.fn()} />);
  expect(screen.getByRole("button")).toHaveTextContent(/^1 \/ 3· Break· Next:Two/);
});
