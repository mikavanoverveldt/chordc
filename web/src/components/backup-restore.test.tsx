import { restoreSummary } from "./LibraryBackup";

const done = { ok: true, added: 0, skipped: 0, copies: [], compilations: 0, favourites: 0, failures: [] };

it("says what a restore added, skipped, renamed and could not read", () => {
  expect(restoreSummary({ ...done, skipped: 3 })).toBe("Nothing new: all of it is already here.");
  expect(restoreSummary({ ...done, skipped: 3, favourites: 2 })).toBe(
    "Restored 2 favourites. 3 charts already here.",
  );
  expect(restoreSummary({ ...done, added: 2, compilations: 1, favourites: 1 })).toBe(
    "Restored 2 charts, 1 compilation and 1 favourite.",
  );
  expect(restoreSummary({ ...done, added: 1, skipped: 2, compilations: 2 })).toBe(
    "Restored 1 chart and 2 compilations. 2 charts already here.",
  );
  const copies = ["a", "b", "c", "d", "e", "f"].map((name) => `${name} (2).txt`);
  expect(restoreSummary({ ...done, added: 6, copies })).toContain(
    "a (2).txt, b (2).txt, c (2).txt, d (2).txt, e (2).txt and 1 more.",
  );
  expect(restoreSummary({ ...done, failures: ["x.txt: not UTF-8 text"] })).toBe(
    "Nothing was restored. Not restored: x.txt: not UTF-8 text.",
  );
});
