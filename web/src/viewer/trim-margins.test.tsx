import { render, screen, waitFor } from "@testing-library/react";
import { SongViewer } from "./SongViewer";
import { contentBox } from "./trimMargins";
import { setViewOption } from "./viewOptions";

/** A page of white paper with black dots. */
function page(dots: [number, number][], width = 100, height = 200) {
  const data = new Uint8ClampedArray(width * height * 4).fill(255);
  for (const [x, y] of dots) data.fill(0, (y * width + x) * 4, (y * width + x) * 4 + 3);
  return { data, width, height };
}

const song = { status: "ready", source: "G", compileOptions: {}, pdf: new ArrayBuffer(1), compile: { pageSize: { width: 100, height: 200 } }, error: null, key: "G", current: true };
const doc = { numPages: 1 };
vi.mock("./useSong", () => ({ useSong: () => song }));
vi.mock("./SheetPage", () => ({
  usePdf: () => ({ doc, from: null, error: null }),
  SheetPage: ({ width, height, crop }: { width: number; height: number; crop: unknown }) => (
    <p data-testid="page">{JSON.stringify({ ratio: +(height / width).toFixed(1), crop })}</p>
  ),
}));
vi.mock("../preview/sheet", () => ({
  drawPage: async () => ({ width: 100, height: 200, getContext: () => ({ getImageData: () => page([[20, 30], [79, 129]]) }) }),
}));
const editor = { toast: vi.fn() };
vi.mock("../app/store", () => ({ useEditor: () => editor }));

beforeEach(() => window.localStorage.clear());

it("takes one box around the ink of all pages, with a little paper left", () => {
  expect(contentBox([page([[20, 30]]), page([[79, 129]])])).toEqual({ x: 14, y: 24, width: 72, height: 112 });
  expect(contentBox([page([[1, 1], [98, 198]])])).toEqual({ x: 0, y: 0, width: 100, height: 200 });
  expect(contentBox([page([])])).toBeNull();
});

it("shows whole pages until switched on, then the trimmed shape", async () => {
  const view = render(<SongViewer path="One.txt" set={{ label: "Set", charts: [] }} shift={0} onShift={vi.fn()} onSelect={vi.fn()} onBack={vi.fn()} onEdit={vi.fn()} />);
  expect(screen.getByTestId("page")).toHaveTextContent('{"ratio":2,"crop":null}');
  setViewOption("trim", true);
  await waitFor(() =>
    expect(screen.getByTestId("page")).toHaveTextContent('{"ratio":1.6,"crop":{"x":14,"y":24,"width":72,"height":112}}'),
  );
  setViewOption("trim", false);
  await waitFor(() => expect(screen.getByTestId("page")).toHaveTextContent('"crop":null'));
  view.unmount();
});
