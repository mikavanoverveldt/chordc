# chordc

Compile plain-text chord charts into clean PDF chord sheets.

* [Use it in the browser](https://mikavanoverveldt.github.io/chordc/). Charts
  you keep there stay in that browser. After the first visit it also works
  offline.
* [Download the Windows app](https://github.com/mikavanoverveldt/chordc/releases):
  unzip and run `chordc.exe`. It is unsigned, so Windows may warn you, and it
  needs the Microsoft Edge WebView2 Runtime (included with Windows 11).
* [Changelog](https://mikavanoverveldt.github.io/chordc/changelog.html): what is
  new in each version.

To install the command-line tool from a checkout:

    pip install -e .
    chordc input.txt -o out.pdf                 # writes out.pdf
    chordc a.txt b.txt -o book.pdf               # one PDF, each chart on a new page
    chordc setlist a.txt b.txt -o list.pdf       # one-page stage set list (--title)
    chordc input.txt -o out.pdf --transpose 2    # +2 semitones
    chordc input.txt -o out.pdf --html           # optional HTML preview
    chordc input.txt -o out.pdf --font-size S    # XL / L / M / S / XS preset
    chordc input.txt -o out.pdf --text-font Inter
    chordc input.txt --one-page                  # retry smaller presets to fit

Input syntax (see `SPEC.md`): `:` section titles (`=` adds a delimiter, and a
double space after any section title starts centred inline text), `@Chorus` to
print an earlier section again (`+2` modulates, `chords` drops its text), chord rows
(`C G Am F`, split bars with `_`, slash chords `C/G`), repeat
groups `( … ) x3`, first/second endings (`1. … 2. …`, ranges `1.-3.`), labelled
brackets over bars (`!span"solo" … !endspan`),
navigation signs (`$` segno, `O`/`o` coda, `D.C.`/`D.S.`/`al coda`/`al fine`/
`fine`/`To Coda`), rests (`r1`/`r2`/`r4`/`r8`), multi-bar rests (`R8`), lyric/annotation lines
starting with `-` (three positional columns split on a double space) or `;`
(literal, spaces kept), chords above the words with `~`
(`~ [Am]Morning [G]light`), annotations in double quotes, boxed band cues
(`!fill !build !break !hits`, `!"drums out"`), alternate changes in braces
(`Cmaj7 {Em7_A7}`, printed small above that bar), and optional `---` front
matter for title/artist/kicker/key.

## Options

Explicit CLI flags win over the chart's front matter, which wins over the
config file (`chordc.yaml`, `.chordc.yaml`, `--config FILE`), which wins over
the built-in defaults. Front matter fills `title`, `artist`, `kicker`, `key`,
`capo`, `tempo`, `time`, `feel`, `duration`, `url`, `date`, `copyright`, `ccli` and
inline `lyrics`; only `#` comment lines may precede it. It may also carry the
chart's layout (`paper`, `orientation`, `font_size`, `bars_per_row`, `align`,
`chord_font`, `text_font`, `section_style`), so it prints the same everywhere.
`tags: wedding, swing` labels a chart for the library and is never printed. A
`tempo` value renders a quarter note and `=120` above
the artist; `kicker` renders small above
the title.
`map: auto` prints the running order with bar counts under the header;
`map: I V C V C B C C` prints your own order as boxed chips and warns about
entries that match no section (see SPEC.md).

| Flag | Default | Effect |
| --- | --- | --- |
| `-o`, `--output FILE` | input name + `.pdf` | output PDF path |
| `-t`, `--transpose N` | `0` | shift every chord by N semitones |
| `-k`, `--key KEY` | front-matter key | transpose into KEY |
| `--source-key KEY` | front-matter key | key the chart is written in |
| `--title TEXT`, `--artist TEXT`, `--kicker TEXT` | front matter | header overrides |
| `--url TEXT`, `--date DATE` | front matter / file mtime | footer overrides |
| `--paper {a4,letter,legal}` | `a4` | paper size |
| `--orientation {portrait,landscape}` | `portrait` | page orientation |
| `--font-size {XL,L,M,S,XS}` | `M` | chord/text size preset; `L` and `XL` are large print |
| `--chord-font FONT` | `chordsheet-font` | chord symbols: `chordsheet-font`, `PatrickHand`, `Inter` (sans serif), `BonaNova` (serif) |
| `--text-font FONT` | `PatrickHand` | all other text: `PatrickHand`, `BonaNova`, `Inter` |
| `--bars-per-row N` | `4` | default bars per row |
| `--bar-numbers {off,row,section}` | `off` | number the first bar of each row; `section` restarts at every section title |
| `--align {left,center,right}` | `left` | chord alignment in a bar |
| `--section-style STYLE` | `regular` | `regular`, `bold`, `italic` |
| `--rehearsal-letters` | off | boxed A, B, C before section titles (`rehearsal_letters`, or *Rehearsal letters* in Sheet options) |
| `--note-reading`, `--note-writing` | `international` | `international` or `german` |
| `--spelling {auto,sharps,flats}` | `auto` | output accidental preference (`--sharps`/`--flats` aliases) |
| `--maj7-style STYLE` | `maj` | `maj`, `j`, `M`, `triangle` |
| `--minor-style STYLE` | `m` | `m`, `dash`, `mi`, `min`, `lower`/`lowercase` (bare lowercase root) |
| `--dim-style`, `--hdim-style` | `dim`, `m7b5` | `circle` for `°` / `ø` |
| `--diagram-dict DICT` | `guitar` | `guitar`, `ukulele`, `mandolin`, `bass`, `bass5`, `none` |
| `--no-diagrams` | off | never draw chord diagrams |
| `--chord-legend` | off | diagrams of every chord in the song under the header |
| `--nns` | off | Nashville numbers relative to the song key |
| `--lyrics FILE` | off | append a markdown lyrics page (`-` for stdin) |
| `--one-page` | off | retry smaller presets until the chart fits one page |
| `--info-line` | off | print key, time, `feel` and capo under the header |
| `--keep-sections` | off | a section that would split over two pages but fits on one starts on the next page (setting `keep_sections`) |
| `--fill-page` | off | share a one-page chart's spare height between sections and rows |
| `--color-chords` | off | give each distinct chord its own colour |
| `--capo-shapes` | off | transpose chords down by the front-matter `capo` |
| `--simplify {triads,sevenths}` | off | beginner chords: triads without slash bass, or up to the seventh; chart and diagrams only |
| `--no-footer` | off | do not draw the footer line |
| `--show-copyright` | off | print the `copyright:` line even without `ccli:` |
| `--page-numbers {1,1/3,off}` | `1/3` | footer page number: `N`, `page N of M`, or none |
| `--turn-cues` | off | `turn: Bridge` at the foot of a page; `Chorus (cont.)` when a section runs over |
| `--html [FILE]` | off | also write an HTML preview |
| `--midi FILE` | off | also write a [MIDI backing track](#midi-backing-track) (one input) |
| `--click` | off | add a click track and a one-bar count-in to `--midi` |
| `--config FILE` | discovered config | YAML settings file |
| `--quiet` | off | suppress warnings on stderr |
| `--warnings-json` | off | print warnings as a JSON array |
| `--version` | | print the version and exit |

Bundled fonts use the SIL Open Font License: Bona Nova,
chordsheet-font (the default chord face, a renamed MuseJazz Medium), Patrick
Hand and Inter. Patrick Hand and Inter bundle a regular face only, so bold
and italic are synthesized.

`--bars-per-row` sets the grid, not a hard cap. All bars in a row use the same
width, `width / max(bars_per_row, bars in row)`. A crowded bar shrinks only its
own chords; a source line with more than 16 bars wraps into additional visual
rows. No chord crosses a bar line.

The input argument defaults to `-` (stdin) and accepts several files. Without
`-o`, one input writes `<input>.pdf`, several inputs write `book.pdf`, and
stdin writes `out.pdf`; `-o -` writes the PDF itself to stdout (progress and
warnings then go to stderr). `--warnings-json` writes to stdout, or to stderr
when the PDF occupies stdout, so the two streams never mix. Exit status is `0`
on success (warnings included), `1` for I/O errors and `2` for invalid usage or
option values (for example `--bars-per-row 0` or `--key Q`).

The footer date is deterministic: front-matter `date:` wins, otherwise a
file input uses its modification date, otherwise the date is omitted. It is
never taken from today's clock, so rebuilding an unchanged chart is
byte-identical. Stdin has no file date; pass `--date` to pin one.

## Compiling several charts

    chordc a.txt b.txt c.txt -o book.pdf

Each source is parsed and laid out independently, then the pages are joined
in argument order, each chart starting on a new page. Every file keeps its own
front-matter title/artist/key (explicit `--title`/`--artist` override all), the
footer counts the configured page-number format across the whole book, and
warnings are prefixed with the source file. `--html` writes one preview with all
pages. Stdin (`-`) cannot be combined with other inputs.

`--toc` puts a contents page in front of the book: title, artist, key and page
per chart, each line a clickable link.

## MIDI backing track

    chordc song.txt --midi song.mid --click

Piano chords and bass in the order a band plays the chart (repeats, endings,
D.C./D.S.), with section markers, at the front-matter `tempo` (a bare number,
else 120) and in the chart's time signatures. Chords share a bar in whole beats
(three in 4/4 are 2 + 1 + 1), `,` strikes the chord again, pushes come early,
`N.C.` and rests are silent. Transposition and `--key` apply; a capo does not
change the pitch. Fermatas are not held.

## Chord diagrams

Put `..` before a chord row to draw a diagram above every chord, or append a
`.` to one chord to draw only that chord's diagram:

    .. C G Am F
    C. Dm7. G7.

`// CHORD FRETS` defines or overrides a shape (six fret characters such as
`x32010`, optionally followed by six fingering characters). A definition line
is invisible: use `..` or a trailing `.` to show the shape:

    // Bb x13331 Cm7 x35343
    .. Bb Cm7

The built-in dictionary is selected with `--diagram-dict
guitar|ukulele|mandolin|bass|bass5` and can be disabled with `--no-diagrams` or
`--diagram-dict none`. Each dictionary covers 12 roots × 10 common qualities;
a deterministic low-position search fills gaps. Diagrams are vector drawings
above the chord row; the row grows to make room, and narrow split-bar slots
shrink the diagram or omit it. Fingering numbers from an explicit `//`
definition are drawn under the grid. See `examples/11-diagrams.txt`. `bass`
and `bass5` show each chord's root, third, fifth and seventh on a 4 or 5 string
neck, marked `R 3 5 7`, with a slash note lowest; they use 4 or 5 character
definitions and ignore guitar ones.

`--chord-legend` (editor: Sheet options, "Chords in this song") draws one
diagram per chord of the song under the header, after transposition and with
your own definitions; chords without a shape are left out and named in a
warning.

## Strum patterns

A line starting with `STRUM` draws stroke arrows with the count beneath, one
eighth note per token: `D` down, `U` up, `x` mute, `-` no strum, `>` accent.

    STRUM >D - D U - U x U

## Examples and corpus

`examples/*.txt` are the feature demos; `examples/corpus/` holds sixteen
complete charts (blues, jazz, pop, gospel, capo, German notes, NNS,
landscape, tabs, rulers and more). PDFs are generated on demand, not committed:

    python scripts/rebuild_examples.py

A corpus chart may declare compile options in a comment, e.g.
`# chordc: {"nns": true}` or `# chordc: {"orientation": "landscape"}`.

`examples/demo/` holds up to five demo sheets that together show everything
chordc can do. The editor is built with them inside: **Demo sheets** (on the
library screen, in the empty editor or in the command palette) opens one as an
unsaved tab, with a bar to step to the previous or next one, and nothing is
written to your library or Drive until you save it.

## Linting

    chordc lint examples/*.txt
    chordc lint song.txt --warnings-json

`lint` compiles each source without writing a PDF and prints warnings as
`FILE:LINE:COL: message` (`<stdin>` for `-`). It exits `0` when every file is
clean and `1` when any warning or read error is found; `--quiet` suppresses
the text and `--warnings-json` emits an array whose items also carry `file`.

## Colours

`pN` colours the next chord, `PN` keeps colour N active until changed, and
`P0` resets to the default foreground. `N` is a palette index (`1`–`9`, see
`SPEC.md`). A hex value (`P1 #f53497`) or a CSS colour name (`P1 yellowgreen`)
may follow the marker. `color_palette: false` in the config disables colours.
`--color-chords` (Sheet options: Color per chord) colours every distinct
chord by itself, diagrams and alternates included; `pN` marks still win.

## Rhythmic hits

`G !rhythm"8 8 4 r4 4"` draws slash notation under the bar: `1 2 4 8 16`, `r`
rest, `.` dot, `~` tie. It warns when the bar is not full.

## Nashville numbers

`chordc song.txt --nns` prints chord roots as degrees relative to the song key
(`C G Am F` in C becomes `1 5 6m 4`). Slash basses become degrees too, and
non-diatonic degrees follow the written spelling (`F#` -> `#4`, `Bb` -> `b7`).
Charts without a declared key use C. The config keys `nns_numerals`
(`arabic`/`roman`) and `nns_minor` (`m`/`dash`/`lower`/`lowercase`) choose the
style (in the editor, *Sheet options → Chord notation* has Nashville numbers and
1 4 5 or I IV V, next to German notes and the diagram instrument); Roman diminished chords are written lowercase with `°` / `ø`.

## Lyrics page

    chordc song.txt --lyrics words.md -o song.pdf
    chordc a.txt b.txt --lyrics words.md -o book.pdf

`--lyrics` appends one lyrics page after the chart (or after the whole book).
The file supports a small markdown subset: `#`–`####` headings, `*italic*`,
`**bold**`, `***both***`, `---` rules, `>` blockquotes and a lone `+` for a
page break. The body font auto-scales to fit the available height (set
`lyrics_font_size` to fix it), long content paginates, and the footer counts
all chart and lyrics pages. `lyrics: *inline text*` in the front matter is a
one-line alternative; `--lyrics -` reads the lyrics from stdin (but not when
the chart itself also comes from stdin).

## Transposing source text

    chordc transpose song.txt --by 2
    chordc transpose song.txt --key D -o up.txt

`transpose` rewrites chord symbols (and `[bracket]` markers) in the source,
updates the front-matter key, and leaves comments, lyrics, annotations,
decorations and line endings untouched. Output goes to stdout by default;
`-o FILE` writes a text file. `--key` can derive the shift from the
front-matter key, or be combined with `--by`; `--by 2` followed by `--by -2`
round-trips every example exactly.

When `--key` and `--by` are combined, the shift to the target key and the
explicit semitone shift are added, matching PDF compilation.

## Text for a chat or mail

    chordc text song.txt
    chordc text song.txt --key D -o song-chat.txt

`text` writes the chart as aligned monospace text: section names, bar pipes,
repeats and endings, with the chords the PDF would show (`--transpose`, `--nns`
and `--capo-shapes` work too). `~` lines keep their chords above the words;
alternate changes, cues and dynamics stand above the bars, as do
articulations, spans, hairpins and rhythm hits, in `[brackets]`.

## Watching

    chordc watch song.txt
    chordc watch song.txt -o song.pdf --interval 0.25

`watch` recompiles the PDF whenever the source's modification time changes
(polling, no extra dependency). `--once` compiles once and exits, which is
handy in scripts. `Ctrl+C` stops watching with status `0`.

## Desktop app

    pip install ".[desktop]"
    chordc app

This opens the editor in its own window, fully offline. Charts live in
`Documents/chordc` by default; click the folder name at the bottom of the
sidebar to pick another. Unsaved drafts are kept on this computer (in `%LOCALAPPDATA%\chordc`
on Windows), not in the library folder.

To build a standalone Windows app in `dist/chordc/`:

    pip install pyinstaller
    python scripts/build_desktop.py

## Live editor

    chordc serve --folder examples

This starts a local editor (default <http://127.0.0.1:8080/>) and opens it in
your browser. The PDF pane uses the real `compile_source` output rendered with
pdf.js, so what you see is the PDF you export. Edits compile after a short
debounce; warnings jump to their line, and a failed compile keeps the last good
page marked **stale**.

The home screen (`#/home`, or the chordc brand in the editor) lists every chart
with title, artist, key, capo, pages and edit time. Search and filter it, drag
charts between folders, then open, edit, rename, duplicate, move, export or
delete them. Rename a folder, or delete it with everything in it, from its
right-click (or long-press) menu.

Search also looks inside the songs: lyric lines, section titles and annotations,
from the start of a word and three characters or more. Accents and punctuation
do not matter. A song found that way shows the matching line under its title,
below the songs found by name.

Search `chords: F G Em Am` or `chords: 4 5 3m 6m` (`4-5-3m-6m`) to list the
charts playing that progression in any key, with the section it is in. Only the
distances between the chords count, so `1 4 5` also finds `4 b7 1`. `C` finds
`C7` and `Cmaj7`, `Em` finds `Em7`; repeated chords count once, `%` and repeats
are played out, a slash bass matters only if you type it, and a match stays
inside one section.

A sheet on screen in the viewer for 30 seconds counts as played. The list then
has a **Played** column ("3 weeks ago · 4×"); sort by it, and again to put the
songs you have neglected first. The history is kept on this device only.

**New chart** (the button, `Ctrl+N` or the sidebar) writes the file straight
away, named after the title, into the folder the library or sidebar is showing
you; an existing name gets a number. A demo sheet stays unsaved until you save it,
which makes your own copy.

**Add keys** appears while some charts have no `key:`. It proposes one for each
from its chords (sure, likely or unsure, with the runner-up); change any of
them, and only the ticked charts are written. Unsure ones start unticked.

Opening a song (double-click, Enter or **Open**) shows its finished sheet beside
the other songs of the list you came from. There you can change the key for
viewing, printing and exporting only (the chart file is never written), zoom,
print or export. The sidebar button (or `Ctrl+B`, as in the editor) hides the
song list and fills the width. `Space`, `PageDown` and the arrows turn the page
(so does a page-turner pedal) and, past the last page, open the next song of the
list; `PageUp` at the top goes back to the end of the previous one. A held key
stops at the end of the song. `+`, `-` and `0` zoom. `Ctrl+K` (`Cmd+K` on a Mac;
in the library, viewer or editor) finds any song by title, artist or key:
`Enter` opens its sheet, `Shift+Enter` edits it. The viewer's song list has
**Search whole library** for the same by touch. The next and previous sheets are
made ready in the background, so moving on is immediate. **Edit** (on a row, in
the viewer, or in the menu) opens the editor, and **View sheet** there goes back
to the sheet, unsaved changes included. A line under the sheet shows your place
in the list and the next song with its key, tempo and capo; click it to open
that song.

In the viewer's **View** menu, **Dark stage mode** (`N`) shows the sheet as light
ink on black, remembered on this device; print and export stay white.
On a wide screen, **Two pages side by side** (`2`) stands the pages in pairs,
fitted to height, and a turn moves on a pair.
**Half-page turns** (remembered per device) turns in two steps: the top of the
next page first covers the top half of the screen, the next turn shows the whole
page (back takes it back); tapping the left or right third of the sheet turns too,
even on a chord.
**Full screen** (`F`) is for the stage: only the sheet shows, page turns and
swipes still move through the list, and `Esc`, or holding the lock for one second,
leaves.
Press the key name to hear its chord, or hold it (keyboard: `Shift+Enter`) for a
drone until pressed again (or until full screen), at the pitch that sounds (with
capo shapes too);
`start: E4` in the front matter (Sheet options: Starting note) sounds that note
instead.
A chart with two or more section titles (headings or boxed floats) gets a strip
of them over the sheet: pick one to jump there.
Click or tap a chord for its notes and its guitar, ukulele or mandolin shape
(your choice of instrument is remembered); click elsewhere or press `Esc` to close.

The star on a chart, in the library or above its sheet, marks a **favourite**;
**Favourites** in the sidebar lists them. They are stored with the compilations,
not in the chart.
Charts with `tags:` show them in the list: click one, or pick it in **Tag**, to
see only those charts. Select charts and choose **Tags** to add or remove them.

A **compilation** (a set list, for example) works like a folder, except that a
song can be in several at once. Adding a song to one or removing it never moves
or deletes the chart. A compilation is listed in its **Set order**, which the
sheet view's song list, next/previous and swipe follow: drag the rows, press
Alt+Up or Alt+Down, or use **Move up** and **Move down** (select a song by
holding it on a phone). Sorting by another column or searching pauses reordering.
Editing a song from a compilation asks whether to edit the
original, which changes it everywhere, or to make a copy for this compilation
only; the copy is a new chart at the top of the library. Named breaks (`Set 2`,
`Break`, `Encore`) go between songs (**Add break above**, or **Add break at end**
on the compilation) and are moved, renamed or removed from their **⋯** button.
They show in the song list and are not songs, so next/previous skips them. They
are part of the set order: a song moved past one changes set, and songs added
later go at the end. Sorting by another column or searching hides them.
Compilations are stored
in `chordc-compilations.json` in the library folder. Renames and moves made in
the editor are followed; ones made outside it are not. **Print set list** in a
compilation's menu (right-click, or ⋯ on touch) saves a one-page PDF in large
type: number, title, key, capo and tempo, in set order, with its breaks.

A compilation's menu (right-click, or `⋯` on touch) has **Export as one PDF**
and **Print set**: opens a wizard for every song in set order (or as the list
is sorted), each on a new page, with page numbers running through the set. The
wizard remembers three switches: a simple clean cover page with the set name
and song count; a contents page with each song's number, title, key and page,
clickable in the PDF (in set order it shows the breaks as headings); and
starting each song on an odd page, adding a blank page between songs where
needed. When a compilation is open, **Export as one PDF**, **Print set**,
**Print set list** and **Add break at end…** also sit in a row of buttons above
its chart list; the menu keeps them too.

The library shows each song's length, and a compilation the total and how many
songs are untimed. It is the front matter `duration: 3:45` (`m:ss` or
`h:mm:ss`), else an estimate marked `~` from a numeric `tempo`, `time` and the
bars as played.

**Settings → Library** backs up the whole library (charts, folders and
compilations) as one zip, and restores such a zip into the library you have open:
identical charts are skipped, a different chart or compilation with the same name
is added as `name (2)`, and nothing is overwritten. A zip can be up to 32 MB.

The same folder is browsed from the editor sidebar, with tabs, rename and
delete. Tabs live in the top bar next to Compile and the single Export menu. Autosave has three modes in
`chordc-editor.json`: **off** writes nothing, **draft** keeps timestamped local
copies that can be restored after a reload, and **file** writes named charts
back to disk after an idle delay. The default is draft; file mode never
replaces a chart with blank content.

Drafts are kept separately for each served folder. Older drafts without a
folder identity are recovered as unsaved tabs and require Save As. Saves
replace the previous file only after the new content has been written
successfully. Deleted files and folders can be undone; their trash is kept
for seven days.

Open charts are checked for outside changes every ten seconds and when the
window regains focus. A chart without unsaved edits follows the file on disk;
otherwise saving stops and the editor asks whether to save a copy, use the
other version or overwrite it.

The preview is a continuous scroll of every PDF page: pages are sized before
they draw, only nearby pages are rendered, and zoom/fit keeps your position.
Clicking a chord, note or text on the sheet selects it in the source (empty
space in a row goes to its line), and the row under the caret is faintly marked.
A failed compile keeps the last good pages marked **stale**; warnings jump to
their line. Drag the splitter or use the keyboard to resize panes; narrow
windows switch to remembered Source/Preview tabs. The editor supports
section/front-matter folding and `Ctrl+Shift+[` / `]` to fold or unfold
everything. `Ctrl+Shift+P` or `F1` lists every command and insert with its
shortcut; type to filter, `Enter` runs.

Editing chords, as one undo step each (all are also in the command list):

- **Format source** (command list, right-click menu, and the key row on phones)
  cleans up the chart: trims trailing spaces, puts chords on single spaces,
  separates glued chords, spaces `_` split bars, barlines and repeat groups,
  and tidies blank lines around sections and comments like the demo sheets.
  Front matter and `<<<` free-text blocks stay as written.
- `F2` on a chord (**Rename chord** in the right-click menu and the phone key
  row) replaces exactly that chord on every chord line, or only inside the
  selection.
- `Ctrl+Alt+Up` / `Down` (also right-click and the key row) moves the chords of
  the selected lines by a semitone; with nothing selected, the whole chart and
  its `key:`.
- `Ctrl+/` (`# line` on phones) comments the current or selected lines out with
  `#`; with nothing selected on a section title it mutes or unmutes the whole
  section.
- `Alt+1` … `Alt+7` types that diatonic chord of the chart's key (`Alt+Shift`
  for sevenths; natural minor in a minor key). On a Mac, Option combinations
  that type `[ ] | #` and the like keep typing them.
- Select degrees such as `1 5 6m 4` or `I V vi IV` and right-click (on touch:
  **Insert**) for **Numbers to chords**, or select chords to turn them into
  numbers or Roman numerals (text to copy or convert back: the sheet draws chord
  names only). As with `--nns`, degrees count from the tonic's major scale (in A
  minor, C is `b3`), and a chart without a key uses C.

Chord completion lists the chart's own chords first, then the chords of the
`key:` (or the last `[A]` key line) with their degree, such as `Am  vi`, then
the rest. Hovering a chord in the source shows its notes, its degree in the key
and a diagram for the chosen instrument (`Alt+I` at the cursor; on touch,
select the chord). `Alt`+click a chord, or press `Alt+Enter` with the cursor on
it (**Hear chord** in the right-click menu, `♪` above a phone keyboard), to
strum it: slash bass included, at the pitch that sounds with the sheet's
transposition and capo (with capo shapes the written chord already sounds).
`Ctrl+Shift+O` (also in the right-click and touch Insert menus) lists the
sections with their bar counts (as `map: auto` gives them): type to filter, `Enter` jumps, `Alt+Up`/`Down`
moves a whole section and `Ctrl+D` duplicates it.

**Sheet options** in the top bar edits the chart's metadata (front matter,
including the kicker) and its compile options: page (footer, page numbers,
grid offsets), transposition, chord notation (including the Nashville minor
marker and colour palette), one-page fitting and fonts (including the lyrics
size). **Save in chart** writes the layout into the front matter; while it is
there, changing those options edits the chart.
Source line numbers start after the metadata block; **Settings → Layout →
Hide metadata** hides that block from the source entirely.
`Ctrl+,` opens **Settings** (System, Light or Dark theme, one of eight accent colours,
fonts, autosave and compile delay); **About** shows the version and a link for
reporting problems.
The **Export** menu writes PDF, HTML, text, a MIDI backing track (with or
without a click) or warnings JSON. **Copy as text** puts an aligned monospace
chart on the clipboard, transposed as shown and fenced with ``` so chat apps
keep the columns.

On phones and tablets (a finger as the main pointer) a tap opens a song and a
long press selects it. In the viewer, swipe sideways for the next song and pinch
or double-tap to zoom. While you type, a row of chart characters sits above the
on-screen keyboard, and Back closes the open menu, dialog or list. With a mouse
nothing differs, however narrow the window.

`Ctrl+S` saves, `Ctrl+Enter` compiles now. The server binds loopback by default
and requires a per-process session token for writes. Options: `--host`,
`--port`, `--config FILE`, `--no-browser`.

The built bundle is committed under `chordc/web/static/`, so a pip install needs
no Node. Run `npm run build` in `web/` after changing front-end code.

## forScore

chordc writes the title, artist (forScore's "Composer") and sounding key into
each PDF, so forScore can fill them in on import. In forScore's **Advanced
options**, turn on **Automatic fetching for new files**, and turn off renaming
the PDF when its title changes so the file keeps its own name. Optionally rename
the "Composer" label to "Artist" in the metadata panel.

forScore splits artists on commas, and a PDF with several songs has only one
title, artist and key.

## Google Drive

In the desktop app or `chordc serve`, charts can live in Google Drive instead of
on this device: connect your account, then switch the storage to Google Drive.
Charts are opened from and saved straight to a `chordc` folder in My Drive;
nothing is synced to a local folder, so you need a connection. Sign-in happens
in your normal browser. `chordc serve --drive` opens the Drive library directly.
Compilations are kept in Drive too (`chordc-compilations.json` in the `chordc`
folder), where they also follow renames and moves made outside the editor.

chordc only gets access to the files it created and the files you pick in its
file picker. **A file added to Drive any other way, even inside the `chordc`
folder, does not appear until you pick it.** Deleting a chart moves it to
Drive's trash.

One-time setup, with your own Google Cloud project:

1. In the [Google Cloud console](https://console.cloud.google.com/), create a
   project and enable the **Google Drive API** and the **Google Picker API**.
2. Set up the OAuth consent screen with user type **External** and add yourself
   as a test user.
3. Create an OAuth client of type **Desktop app** and download its JSON.
4. Save it as `google-client.json` in the app data folder
   (`%LOCALAPPDATA%\chordc` on Windows, `~/Library/Application Support/chordc`
   on macOS, `~/.config/chordc` on Linux).

While the consent screen's publishing status is **Testing**, Google signs you
out every 7 days; publishing the app to production avoids that. The sign-in is
stored next to the client file (encrypted for your Windows user; on other
systems readable only by you).

## Browser-only site

The same editor as static files with no server: Python runs in the browser
through Pyodide. It needs Node and Python to build, a network connection on the
first build (to fetch the pinned wheels) and about 10 MB (compressed) on a
visitor's first load.

    cd web
    npm ci
    npm run build:browser          # writes dist/browser/

`.github/workflows/pages.yml` publishes it to GitHub Pages on every push to
`main` or `dev`, reading the three Google Drive values below from repository
variables of the same names: `main` as the site itself, `dev` as
[the beta](https://mikavanoverveldt.github.io/chordc/beta/) (`VITE_BETA=1`), which
keeps its own charts in the browser; Google Drive is the same for both. To host it elsewhere, upload `dist/browser/` as it is from the
repository root to Cloudflare Pages
(`npx wrangler pages deploy dist/browser`) or Netlify
(`npx netlify deploy --dir dist/browser --prod`). Those two read its `_headers`
file, which sets the security and caching headers; GitHub Pages ignores it.
The largest file is under 10 MB,
within Cloudflare Pages' 25 MiB per-file limit.
`npm run test:e2e:browser` builds the site and checks it in a real browser.

The site keeps a copy of itself in the browser, so after the first visit it opens
without a connection (flight mode), and it can be installed as an app from the
browser's menu (on iPhone and iPad: Share, then Add to Home Screen). When a newer
version has been downloaded, **Update available** offers to reload; it never
interrupts a song being viewed. Charts kept in the browser work offline; Google
Drive needs a connection.

Google Drive is optional. Use the same Google Cloud project as for the desktop
app (see [Google Drive](#google-drive)), so that both see the same charts:

1. Create an OAuth client of type **Web application** and add the site's origin
   (`https://your-site.example`) to **Authorised JavaScript origins**.
2. Create an API key, restricted to the **Google Picker API** and to the site
   and `https://docs.google.com/*` (HTTP referrer restrictions).
3. Before building, put these public values in `web/.env.local` or in the
   environment. The app id is the project number.

        VITE_GOOGLE_CLIENT_ID=...apps.googleusercontent.com
        VITE_GOOGLE_API_KEY=...
        VITE_GOOGLE_APP_ID=123456789012

Two limits of the browser-only site: Google signs you out after an hour, so you
sign in again (**Keep me signed in** keeps the sign-in across browser restarts
until then); and charts kept in this browser are lost when its site data is
cleared, so back up the library (**Settings → Library**) or keep it in Drive.

## Library API

The core is a pure library; the CLI is a thin wrapper:

    from chordc import parse, layout, Settings, check_layout, render_pdf

    doc = parse(text)                 # AST + structured warnings
    result = layout(doc, Settings())  # primitives + geometry boxes
    render_pdf(result, "out.pdf")

For the shared CLI/editor pipeline, pass optional `RenderOptions` to
`compile_source`:

    from chordc import RenderOptions
    from chordc.compile import compile_source

    options = RenderOptions(transpose=2, one_page=True)
    lay, result = compile_source(text, Settings(), options)

A front-matter `capo: N` adds `Capo N` to the footer. Pass
`--capo-shapes` when the written chords are sounding chords: they are then
transposed down by N so the printed symbols are the shapes to finger with the
capo in place (the declared key stays the sounding key).

`check_layout(result)` asserts the layout invariants (no text overlap, items
inside the margins, chords inside their bar, volta/repeat marks on bar lines).
Parse warnings are `(line, column, message)` records; they are printed to
stderr by the CLI and never change the rendering.

## Status

Autofit, split/slash chords, repeats and voltas, navigation signs, multi-column
text and comments are supported. A4, Letter, Legal, portrait and landscape are
supported; bundled OFL fonts fall back to Helvetica. Out-of-scope syntax never
crashes: it renders best-effort or is ignored, with a warning.
