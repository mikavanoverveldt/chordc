import { fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react";
import { api } from "../api/client";
import { SingerKeys } from "./SingerKeys";
import { useSong } from "./useSong";

const tab = { path: "a.txt", source: "---\nkey: C\nkeys: Anna Bb\n---\nC" };
vi.mock("../app/store", () => ({
  useEditor: () => ({ tabs: [tab], preferences: { chartDefaults: { transpose: 3 }, chartOverrides: {} } }),
}));
vi.mock("../api/client", () => ({ api: { compile: vi.fn(async () => ({ ok: false, metadata: {} })) } }));

it("compiles in the singer's key, with the shift counted from it", async () => {
  const { rerender } = renderHook(({ shift, key }) => useSong("a.txt", shift, key), {
    initialProps: { shift: 0, key: "Bb" },
  });
  const sent = () => vi.mocked(api.compile).mock.lastCall?.[1];
  await waitFor(() => expect(sent()).toEqual({ key: "Bb", transpose: 0 }));
  rerender({ shift: 1, key: "Bb" });
  await waitFor(() => expect(sent()).toEqual({ key: "Bb", transpose: 1 }));
  rerender({ shift: 0, key: "" });
  await waitFor(() => expect(sent()).toEqual({ transpose: 3 }));
});

it("picks a singer, and pressing again goes back", () => {
  const onPick = vi.fn();
  const singers = [{ name: "Sam", key: "G" }, { name: "Anna", key: "Bb" }];
  render(<SingerKeys singers={singers} picked="Bb" disabled={false} onPick={onPick} />);
  const anna = screen.getByRole("button", { name: "Anna, key B♭" });
  expect(anna).toHaveAttribute("aria-pressed", "true");
  fireEvent.click(anna);
  fireEvent.click(screen.getByRole("button", { name: "Sam, key G" }));
  expect(onPick.mock.calls).toEqual([[""], ["G"]]);
});
