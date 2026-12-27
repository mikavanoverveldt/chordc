# SPEC.md — Chord Sheet text grammar & rendering rules

Condensed from the public manual (<https://www.chordsheet.com/manual/>), the public
example sheets, and black-box observation of input/output pairs.
This is a **clean-room** description of *behaviour*, written from scratch.
It is normative.

---

## 1. Input: one plain-text block ("chord data")

Lines are typed by their **first character**. Whitespace between chords is not
significant, but leading whitespace is preserved for literal lines.

| Prefix | Meaning |
|--------|---------|
| `#`    | comment line — ignored entirely |
| `-`    | text line (annotation). Also `-` alone = vertical spacer |
| `;`    | literal text line — spaces preserved, no 3-column mode |
| `~`    | lyric line with chords above the words (§1.5) |
| `:`    | section title (boxed, no bar-line delimiter) |
| `=`    | section title **and** section delimiter (double bar line before/after) |
| `+`    | page break. `+ Chorus` = page break + `= Chorus` |
| `<`    | floating section title, left-aligned, attaches to the following row |
| `>`    | floating section title, right-aligned, attaches to the following row |
| `<-` / `<=` | left floating title variants (arrows before the label) |
| `>-` / `>=` | right floating title variants (arrows before the label) |
| `<:` / `>:` | boxed floating title (like `<=` / `>=`, but no delimiter) |
| `<<<` … `>>>` | free-text block: lines kept verbatim (spaces too), indented ~8pt, normal text size; an unclosed `<<<` runs to end of file |
| `X`    | alone on a line: empty space of chord-row height |
| `@`    | reprint an earlier section: `@Chorus` (§1.6) |
| `//def` | chord-diagram definition line (see §5.5) |
| anything else | a **chord line**, unless a pasted heading or lyric (§1.0) |

**Style prefixes.** One or more of `b` (bold), `i` (italic), `u` (underline),
`r` (regular) may stand directly before `-`, `=`, `:` or `;` (`b- `, `bui= `)
and after a float marker (`<b= `, `>bu- `). They set the font of that line;
`b=`/`b:` also draws a thicker box. Such lines are never chord lines.
Line endings `\r\n` and `\r\r\n` both count as one line break.

A leading `---` front matter block holds `key: value` lines. `tags: wedding,
swing` is a comma-separated list of library labels (case-insensitive; `[a, b]`,
quotes and `#a` accepted); it is never printed.

### 1.0 Pasted songs
An unprefixed line outside an open repeat group is checked before it is read
as a chord line:

* A line holding only `[Name]` or `Name:` is a `: Name` section title. Names,
  any case, optionally numbered: verse, chorus, pre-chorus, bridge, intro,
  outro, tag, interlude, solo, refrain, instrumental, ending.
* Obvious prose is a `-` text line, with one warning. It has at least two plain
  words that are not chords or markers, at least twice as many as its other
  words (the word `a` counts as neither), fewer than two unmistakable chords
  (`A`, `Am`, `Do`, `Add`, `Dim` are also words), and no `|`, `_`, `%`, `"` or
  repeat count (`x3`). Mistyped chords (`Amm`, `Gmaj8`) are not prose.

The editor's highlighting and source transposition follow the same rule.

### 1.1 Chord lines

* A chord line is a sequence of *cells*. Whitespace separates cells.
* Each cell becomes one **bar** unless it contains the glue character `_`,
  in which case the `_`-joined parts are **split-bar** changes inside one bar.
  * `Dm7_G7 Cmaj7` → 2 bars: `[Dm7|G7]` (split) and `[Cmaj7]`.
* Glue is **lenient about whitespace**: `Dm7_G7`, `Dm7 _ G7` and `Dm7 _G7`
  all produce the same split bar. A standalone `_` with no chord on either
  side is ignored (never a warning). `Dm7 _ G7` is the preferred written form
  in the examples because it stays readable.
* `{...}` = alternate changes for the bar before it (`Cmaj7 {Em7_A7}`),
  printed small in parentheses above that bar, shrunk to fit it. Chords only,
  separated by `_` or spaces; they transpose and follow the notation options
  and NNS. Before the first bar of a line it goes above that bar; on a line of
  its own, above the last bar so far. Voltas and other marks sit above it.
* `X` as a whole cell is an **indent** marker: one empty grid cell before the
  next bar, so `X B C D` lines up under columns 2-4. `XXCD` = `X X C D`.
  Trailing `X` cells are right-hand spacers (the row has more, narrower cells).
* An empty cell cannot occur; use `*` (blank chord, invisible) instead.
* A chord cell may carry trailing modifiers (see §3).
* Repeat sections use parentheses: `(A B C D)` and may be suffixed `x3` or `3x`
  → renders a repeat bar line at the start/end plus the label `x3`.
* First/second endings: `1.` … `2.` … inside a chord line introduces volta
  brackets; `1.-3.` style ranges are also accepted.
* `||` forces an explicit double bar line between the surrounding bars.
* `%`  = simile / reprint mark, one bar.
* `%n` = reprint the previous *n* bars (`%1`, `%2`, `%4`, …). The selected
  bars are expanded so the row has real bar content; if fewer than *n* bars
  exist only the available bars are used and a warning is emitted. `%0` is
  invalid: it warns and adds no bars.
* `%%` = simile mark covering two bars. `%` draws a vector glyph (dot, ~45°
  slash, dot); `%%` draws one glyph (dot, two slashes, dot) centred on the
  thin bar line shared by its two bars, with any annotation above it.
* Time signature per bar: `3:4`, `2:4`, `6:8` … The signature belongs to the
  bar that follows it and is drawn small, just after that bar's opening bar
  line. In a row that opens with a repeat or double bar it sits in the
  margin, left of that bar, unless written after the `(` (`(4:4 D`). A time signature or bar line ends `_`
  glue.
* `r1`, `r2`, `r4`, `r8`, `r16` = rests; a trailing `.` makes a dotted rest
  (`r2.`). Rests take a beat slot like a chord, chain (`r4_r4_r4_r4`), mix
  with chords (`r2._D`), and are never transposed. Each is a vector glyph
  starting at its beat (`role: "rest"`, `meta.rest` = its kind): engraved
  shapes that keep their size; a bar of only rests spreads them out.
* `R8` (capital `R`, 2 to 999, a whole cell) = multi-bar rest: one cell with a
  thick H-bar and the number above it, counting as that many bars (`%n`
  included; a partly reprinted one is shortened). `_` never joins it. Lowercase
  `r8` stays an eighth rest; `R1` and `R4_r4` are ordinary rests.
* `diamond` or `<>` = hollow diamond above the previous chord, left aligned.
* `fermata` = fermata above the previous chord, left aligned.
* `<` / `<<` **immediately before** a chord = push (8th / 16th): a small note
  glyph with a tie above-left of the chord; no cell or bar.
* `^` after a chord = tie symbol: over the bar line after the last chord of a
  bar, else next to the chord; a stand-alone `^` also ties over the bar line
  into the next bar.
* `,` = stroke: a full-size `/` that takes a beat slot in the same bar
  (`A,,,` = A / / /, `A,B` = A / B, `C,_F,` = C / F /; `,` or `,,,,` alone is
  a bar of slashes). Trailing strokes belong to the last part only.
* `[` … `]` draw `(` before the first and `)` after the last chord inside,
  also across bars.
* `||` at the end of a row draws a double bar after its last bar. A dropped
  token never leaves `_` glue that joins the following cells.
* `TAB`, `TAB1`..`TAB7` as a whole cell = a row of 1–7 TAB staff lines.
* A line starting `STRUM` = a strum pattern, one eighth note per token: `D`
  down, `U` up, `x` mute, `-` no strum, `>` before or after a stroke = accent
  (`STRUM >D - D U - U x U`). Arrows are drawn with the count beneath
  (`1 & 2 &`; `1 2 3` in x:8), restarting each bar of the meter (a change on
  the row right below counts); more than 32 eighths wrap. A `#` comment may
  follow. At least half of the words must be strokes, else the line is read as
  usual.
* `RULER` / `SOLID` / `DASHED` / `DOTTED` (+ optional width digit 1–9) = a
  ruler line of that style and width.
* `!name`, `!name"argument"`, `!"text"` (the name `text`), `!<` and `!>` are
  marks. A mark belongs to the next chord on its line, else it trails the last
  one (also before `)` or the next ending, except dynamics, `!<`, `!>` and
  `!span`, which wait for the next chord). It is not a cell or a chord (never transposed or counted, `_` glue
  holds, `Dm7_!name G7`) and `%n` copies it with its bar. A line of only marks waits for the
  next chord. An unknown name warns and prints nothing.
* `!pp` `!p` `!mp` `!mf` `!f` `!ff` `!sfz` = dynamics: bold italic under the
  chord they belong to (the start of its bar when it opens the bar). After a
  line's last chord they go to the next line's first bar; after the last chord
  of the chart they stay on it.
* `!accent` (`>`), `!marcato` (`^`), `!stacc` (dot), `!stop` (caesura `//`) and
  `!choke` (`+`) are marks that belong to the chord *before* them on the line
  (with none, the next one), and print centred above it, stacked if several,
  under any `{...}` alternates. First and second ending brackets go over every
  mark of their bars. In a split bar `Dm7_!stop G7` marks the `Dm7` and `Dm7_G7 !stop` the `G7`.
* `!fill`, `!build`, `!break`, `!hits` and `!"drums out"` print a small bold
  boxed cue above the bar, at its chord (a trailing one at the bar's end). Named
  cues are capitals and take a detail (`!break"2 bars"`); `[C]` in cue text is
  transposed. Cues that would touch stack upwards.
* `!span"label"` … `!endspan` draws a labelled bracket with end hooks over
  whole bars: from the bar of the next chord to the bar of the chord before
  `!endspan`. A further `!span` ends the open one. Where it runs on to another
  row the end is open and the label repeats as `(label)`. A missing
  `!endspan` brackets the rest of that line; it and a stray `!endspan` warn.
* `!rhythm"8 8 4 r4 4"` after a chord (or before it at the start of a line)
  draws that bar's hits under it: values `1 2 4 8 16`, `r` rest, `.` dot, `~`
  tie (leading or trailing `~`: across the bar line). Slash noteheads with
  stems, diamonds for `1` and `2`; eighths and sixteenths are beamed by beat
  (dotted beats in `6/8`, `9/8`, `12/8`). Several in one split bar join up. It
  warns when the values do not fill the time signature in force (per bar, else
  front-matter `time`, else 4/4); a lone `r1` fills any bar.
* `NC` and `N.C.` are the same no-chord marker: the cell renders the marker
  but no chord and no diagram. `*` is different — it is invisible.
* `!<` / `!>` = crescendo / diminuendo: a hairpin under the bars, from the next
  chord (after a line's last chord: from the next line). It stops just before
  `!end`, a dynamic (`!ppp`..`!fff`, `!fp`, `!sfz`) or the next hairpin (after a
  line's last chord: at that chord's bar line), else at the end of its section.
  A dynamic on the opening chord is where it starts. Over a row break it stays
  partly open and resumes on the next row.

### 1.2 Floats (floating row labels)
A leading `<` or `>` followed by whitespace begins a floating label for the
**following** row. The single-character forms and the arrow forms are
equivalent:

* `> guitar joins` — text at the right edge of the following row.
* `< 5` — short label in the left margin of the following row (a bar number
  or short text).
* `<- intro` / `<= intro` — left-aligned variants; `<=` also draws a box.
* `>- text` / `>= text` — right-aligned variants (`>=` boxed).

`<=` and `>=` also delimit a section like a `=` title (§5.2); unlike `=`, a
following `:` title closes it with a double bar. `<:` / `>:` do not.

The space after the marker is optional for the arrow forms:
`<=First A` and `>-Half-Note Feel` are floats.

Floats are drawn at text size, vertically centred on the row. A left float
starts at the left page edge (further in with `offset_left`), and moves or
shrinks only to stay clear of the first bar (pure numbers italic); a right
float ends at the right page margin. A float with no room beside the row (a
left one would shrink below 0.7) sits just above that end of the row. Boxed floats draw a box; style letters
(`<b=`, `>u-`) apply.

A `<`/`>` **immediately followed by a chord** is a push, not a float
(see §1.1). Floating labels never create a chord bar; only `[D]` markers in them transpose.

### 1.3 Text line columns
Text columns are **positional**: column 1 is left-aligned at the staff edge,
column 2 is centred, column 3 is right-aligned at the opposite edge. A line
with two columns is therefore left + centre (not left + right). Columns are
separated by a **double space**; a fourth column warns and is merged into the
third. Literal (`;`) lines keep all spaces → single column only.
Columns are placed by their bold width, whatever the style. A centre column
that would run into a neighbour is centred in the gap; only texts that cannot
share one line are shrunk or wrapped.

Leading spaces after the prefix select the column: a run of two or more spaces
right after the prefix means column 1 is empty. `-  text` is centred,
`-  centre  right` fills columns 2 and 3, and a run of five or more spaces
(`-     text`) means columns 1 and 2 are empty, so the text is right-aligned.
The same rule places the box of a `:`, `=` or `+` title: `=  Title` centres
the box.

### 1.4 Section inline text
A section title can carry inline text after the first run of two or more
spaces: `: Verse  some words`. The title box is column 1; further space-runs
fill column 2 (centred on the staff) and column 3 (right-aligned):
`= annotations  example  tip` draws the box, a centred "example" and a
right-aligned "tip". A fourth column is merged into the third. This applies to
`:`, `=` and `+ Title`, and a `[D]` marker inside the text still transposes.

With `rehearsal_letters` on, each of those titles (not floats, not empty
titles) gets a boxed letter before it: A, B, C … Z, AA. The same title (any
case) over the same chords in the same bars (or, without bars, the same chords
over its words) reuses its letter, as does a repeated title with no chords
under it.

### 1.5 Chords above the words
`~ [Am]Morning [G]comes a[C]round` prints every `[chord]` above the syllable
that follows it, smaller than grid chords, with the words in the text font.

* Chords transpose and follow capo shapes, key, spelling, German names,
  chord style, Nashville numbers and the lasting `P1`–`P9` colour. A preceding
  `[A]` key line applies.
* A chord that would run into the one before moves its syllable right; a word
  split that way gets a hyphen (none where one is written).
* A long line wraps at spaces with a hanging indent, and inside a word (with a
  hyphen) only when the word is wider than a line. Its chords stay with their
  syllables and the wrapped line stays on one page when it can.
* `[*softly]` prints a note in italics; any other non-chord in brackets prints
  the same way and warns. An unclosed `[` is printed and warns.
* `~` and `STRUM` lines may stand between the rows of an open repeat.
* Leading spaces are kept, `#` and `"` are ordinary characters. A line without
  chords takes no chord height; an empty source line separates verses; `~`
  alone is a spacer.

### 1.6 Reprinting a section
`@Name [+N] [chords]` prints the nearest section above with that name again:
its title and its rows.

* A section is what a `:`, `=` or `+` title (or a pasted heading) or a
  `<=` / `>=` float starts, up to the next one or the next `@` line. Names
  ignore case, spacing and `[ ]` brackets. Reprints are never a source.
* `+N` / `-N` modulates the copy N semitones (chords, `~` and `{...}` chords,
  `[D]` markers, `[key]` lines). Nashville numbers stay relative to the key in force, so write the new
  `[key]` above the `@` line to keep the same numbers.
* `chords` leaves out the section's text lines; a section made only of `~`
  lines keeps their chords and drops the words.
* The copy has no segno, coda, D.C./D.S., `fine`, `//` diagram rows or page
  breaks. Clicking it in the preview goes to the `@` line.
* An unknown name warns (with a suggestion) and prints only the name as a
  section title.

---

## 2. Chord notation (input)

A chord cell is:

```
[<|<<]?  ROOT  QUALITY?  [EXTENSIONS/ALTERATIONS]  [/BASS]?  [ "annotation" ]?
```

* **Root**: `A`–`G` plus optional accidental `#`/`b` (`B♭`, `F#`, `Bb`).
  * `Bb` in *international* mode = B-flat; in *german* mode `B` = B-flat and
    `H` = B.  (config: `notes.read`)
* **Minor**: `m`, `mi`, `min`, `-`, or a **lowercase** root letter (`a` = Am).
* **Major**: plain uppercase root. `maj`/`Maj`/`M`/`j`/`Δ`/`△` for major-7
  style names (`AMaj7`, `AmMaj9` are one chord).
* **Extensions**: `6 7 9 11 13`.
* **Alterations**: `b5 #5 b9 #9 b13 #11 alt add2 add9 add#11 sus2 sus4 sus 4 2`.
* **Diminished**: `dim`, `dim7`, `o`, `°`.
* **Half diminished**: `m7b5`, `ø`.
* **Augmented**: `+`, `aug`; a trailing `+` is normalised (`Ab7+` → `Ab+7`).
* **Power**: `5`.
* **Sus**: `sus4`/`sus2`/`sus`, shorthand `4`/`2`.
* Parentheses for disambiguation: `B(b5)`, `Bm(b6)`, `G(#11)`, `G(#11)`.
* **Slash**: `C/G`, `D/F#`, `*/G` (*blank* chord with moving bass → bass only).
* `*` = blank chord (nothing printed).
* `NC` / `N.C.` = no-chord marker.
* Optional suffix in double quotes: `E7 "some annotation"`.
* Optional question mark: `Bm7b5?` → renders the chord in parentheses
  (an *optional* chord).

* **Six-nine**: `6/9`, `/9`.
* A parenthesis written onto a chord (`C(add9)`, `C(sus4)`, `C7(b9,#11)`) is
  part of it; a `(` after a space opens a repeat. After a number `-`/`+` mean
  flat/sharp (`C7-9` = `C7b9`, `C7+5` = `C7#5`).

### 2.1 Output spelling variants (config `chord_style`)
| Concept | variants |
|---------|----------|
| major 7 | `Cmaj7`, `Cj7`, `CM7`, `C△` (the hollow triangle alone means maj7: `Cmaj9` → `C△9`, `AmM7` → `Am△`) |
| minor    | `Am`, `A-`, `Ami`, `Amin`, (letter case) |
| diminished | `Adim`, `Adim7`, `Ao`, `A°` |
| half diminished | `Am7b5`, `Aø7` |
| slash | `C/G` |

`minor_style: lower` (alias `lowercase`) writes a minor chord as a bare
lowercase root (`Am7` → `a7`, `Ammaj7` → `a△` with the triangle style, `Am7b5` → `aø7`
with the circle style).  With
`note_writing: german` the writer prints B natural as `H` and B-flat as `B`
for roots and slash basses, including transposed chords (reading already maps
`H`/`B` to B/B-flat).

Typography: with the default `chordsheet-font`, chord symbols use
the font's special glyphs: one size and baseline, plain advances; `maj`, `sus`,
`dim`, extensions, `add`, `°` and `+` are designed glyphs (`△`, `ø`, `alt`,
`sus2` and the parentheses of `(b5)` are composed from them).  Slash chords are
smaller and stepped: chord raised, `/` on the baseline, bass lowered.  In
Nashville numbers a space sets the suffix off from the numeral.  Other chord
fonts draw plain scaled text: small raised accidentals and extensions, quality
words at ~3/4 size, smaller optional-chord parentheses, slash chords inline.
The other bundled Bona Nova fonts use lining figures (their old-style default is
remapped).
Chords are placed and shrunk bar by bar (5.2).

---

## 3. Navigational markers (own line or trailing token)

| Token | Renders |
|-------|---------|
| `fine` | "fine" |
| `$` | segno (𝄋) |
| `o` (lowercase) | coda — *from* (⊕) |
| `O` (uppercase) | coda — *to* (⊕) |
| `D.C.` | D.C. |
| `D.C. al fine` | D.C. al fine |
| `D.C. al coda` | D.C. al coda |
| `D.C. al coda con rep.` | … |
| `D.C. al coda senza rep.` | … |
| `D.S.` | D.S. |
| `D.S. al coda` / `con rep.` / `senza rep.` | … |

A marker written **before the chords** on a line attaches to that line's
**first bar**; its sign (`$`, `O`) draws in the left margin above the row
start (*start* marker) and the row reserves a little space above. A trailing
token attaches to the bar it follows, and a marker on its own line attaches to
the **last bar of the preceding chord row** (*end* marker). A trailing `o` is
a coda sign hanging just left of the bar line after that bar. End texts (D.C.,
D.S., `fine`) use the chord font, right-aligned just before the bar line above
the row, shrunk to stay inside their own bar. `fine` also
ends its bar with a double bar line. Markers are labels, never chords: they
are not transposed, counted as bars or included in NNS output.
A repeat count keeps the written form (`4x`, `x3`) and is centred on the
closing `:|`, standing on the bar top (right of it if a `D.C.`/`fine` text is
there; that text moves above it), with `role: "repeat_times"`; its row is a little taller.
The segno and coda are the chord font's glyphs drawn as outlines, never text
letters (Tier 4.2).

---

## 4. Transposition & Nashville Number System

* `--transpose N` — shift every chord by N semitones. Positive ⇒ sharps are
  preferred, negative ⇒ flats (site behaviour). Slash basses transpose too.
* `--key X` — transpose from the song key to X. `--key` alone is enough when the
  chart declares a key (`--source-key`); the CLI accepts `--key` plus
  `--source-key`.
* `[square brackets]` around a token inside a **text line / section title**
  marks it as transposable (e.g. `= Verse in [D]`). This works in text lines,
  titles, floats and annotations; the brackets are not printed. `[#]` prints
  ♯ and `[b]` prints ♭.
* `--simplify triads|sevenths` — beginner chords, applied to the printed chords
  and their diagrams (`//` rows too, one shape per resulting name); the source
  and the key are untouched. `triads` keeps major, minor, dim, aug, sus and
  power chords and drops the slash bass (`Cmaj9` → `C`, `Bm7b5` → `Bdim`,
  `G/B` → `G`, a lone `/B` is left empty). `sevenths` keeps the seventh and
  the bass (`C13` → `C7`, `Cmaj9` → `Cmaj7`, `C6` → `C`).
* `--nns` — render chords as Nashville numbers relative to the
  song key. Style variants: Arabic vs Roman numerals, minor as `m` / `-` /
  lowercase roman.
  Degrees: `1 2 3 4 5 6 7`, accidentals `b`/`#` for non-diatonic degrees.
  The quality after the degree is drawn as a superscript after a small gap
  (`5 ⁷`, `2m ⁷`).  Without a key (front matter, `--key`, or a `[key]` line
  before the first row) NNS assumes C and warns.
* Front matter `start: E4` (C4 is middle C; no octave means 4) is the note the
  viewer sounds when the key name is pressed. It is a concert pitch: transposing
  moves it, capo shapes do not. Nothing is printed.
* A line holding only a key in brackets (`[A]`, `[F#m]`) is a key change, not
  a chord row: NNS re-bases from the next row on, and `[A]` is printed small
  in the left margin of that row.

---

## 5. Rendering

### 5.1 Page
* Paper A4 portrait by default; Letter, Legal and landscape are supported via
  the `paper` / `orientation` config keys. All six paper × orientation
  combinations have layout snapshots and a PDF MediaBox check (Tier 4.4).
* White background; black (or configured) foreground.
* A chart may carry its layout in the front matter: `paper`, `orientation`,
  `font_size`, `bars_per_row` (1â€“16), `align`, `chord_font`, `text_font` and
  `section_style`, with the values of the settings of the same name (case is
  ignored). They beat the config file and editor defaults; CLI flags, API
  options and Sheet options still win. An invalid value warns and is ignored.
* Header: title left, artist right, small caps, one shared size (20 pt at M, S
  and XS, 24 at L, 28 at XL); both shrink, then truncate with `â€¦`, to fit one
  line.
  A front-matter `kicker` renders small above the title, and a front-matter
  `tempo` renders above the artist (a number as a quarter note and `=120`,
  other text as written); an absent field means no kicker. Thin rule underneath.
* Song map: front matter `map:` draws the running order under the header on
  the first page. `map: auto` lists the section titles (and `<=`/`>=` floats)
  with the bars written in each, and the bars played when repeats or endings
  make that differ, `Intro 4 - Verse 8 (16 played) - Chorus 8 x2` (`x2`: the
  section comes twice); equal neighbours merge. Any other value (`map: I V C x2 B`, or
  comma separated for names with spaces) draws one boxed chip per entry; an
  entry matching no title (full name, start of it, or initials: `V`, `V2`,
  `PC`) is still drawn and warns.
* Credits: `ccli:` adds a small line above the footer on each chart's first
  page, `© 2024 Name · CCLI Song # 1234567`, from `copyright:` and `ccli:`.
  `copyright:` alone is not drawn unless `show_copyright` is on. A leading
  year or `(c)` gets `©`; a `ccli` that is not a number is written after
  `CCLI`. A long line shrinks, then truncates. `footer: false` hides it too.
* `info_line: true` (`--info-line`) prints `Key G · 4/4 · Shuffle · Capo 2`
  under the rule on every chart page, from front-matter `key`, `time`, `feel`
  and `capo`; absent fields are left out. The key is the sounding key and follows
  transposition. The footer then omits `Capo N`.
* Front-matter `duration: 3:45` (`m:ss` or `h:mm:ss`; anything else warns) is
  the song's length, shown in the library, not on the sheet. Without it the
  length is the bars as played (repeats, endings, D.C./D.S.) at a numeric
  `tempo`, marked `~`; a song with neither, or no bars, is untimed.
* Footer: URL/source, page number, `last edited` date. `page_numbers` selects
  `1/3` (`page N of M`, default), `1` (`N`) or `off`. `footer: false`
  hides the whole footer. Lyrics and book pages count in the total. The edited
  date is resolved in this order: front-matter `date:`, then the
  source file's modification time, then omitted. It is **never** "today", so
  recompiling an unchanged file is byte-identical. Examples pin `date:` so a
  full regeneration produces no diff.
* `turn_cues` (off by default): every page of a chart but the last prints
  `turn: Bridge` bottom right, naming the section the next page opens with
  (`turn` when it has none). A section that runs over a page break repeats its
  title there as `Chorus (cont.)`; after a `+` it is left out if it would cost
  a page. The date makes way for the cue.
* Chord font: `chordsheet-font` by default, size depends on `font_size`
  setting (XL / L / M / S / XS: 46, 40, 34, 29, 24 pt). `L` and `XL` are
  large print: chords, text, titles, diagrams and row pitch all grow, and
  `one_page` steps down through the presets. `chord_font` may instead be
  `PatrickHand`, `Inter` or `BonaNova`; `text_font` (one of those three, default `PatrickHand`) sets
  all other text, including the lyrics page.
* Fill the page (`--fill-page`, off by default): a chart that takes one page
  shares its spare height between the gaps above its sections and chord rows,
  a section gap taking the larger share. Gaps grow by at most 0.8 (section)
  and 0.35 (row) of the row pitch; text lines above a chord row move with it.

### 5.2 Grid
* `bars_per_row` (default 4, "nob"). Every bar in a row has the same width:
  `cell = width / max(bars_per_row, bars_in_row)`. Width is never
  redistributed between bars, so a row with fewer bars has wider cells and
  bars of different rows stay aligned.
* Chords are placed **per bar** as a flex row with weighted spacers, in points
  at every font size. A single chord has 1 part of the free space before it and
  6 after (centre 1:1, right 6:1); the chords, strokes, rests and `*` blanks of
  a split bar get equal gaps before, between and after. Slash chords take 2 pt
  extra, a closing `:|` takes 12 pt from the bar, a time signature inside the
  bar moves the chords on. A bar whose gaps would fall under 5 pt shrinks its
  own chords (strokes and rests with them), which then hang from the same top
  as full-size ones; other bars are untouched and there is no size floor.
  Chords never cross a bar line.
* A source line is one visual row up to 16 bars; more bars than
  `bars_per_row` just give narrower cells (width / n). Only past 16 bars is it
  split into rows of 16; interior chunks end with a continuation bar line.
  Cells are whole points wide. With seven or more cells in a row,
  left-aligned single chords are centred.
* `bar_numbers` (`off` default, `row`, `section`) prints the number of each
  row's first bar small in the left margin, level with the bar top (or in the
  nearest free spot), without moving rows. Every written bar counts once:
  split bars are one, `%%` is two, `%n` counts the bars it expands to, endings
  are numbered straight through and repeats are not played out; `R8` is eight
  and `X` cells are not bars. `section` restarts at 1 at every `:`, `=` or `+` title and boxed
  float (`<=`, `>=`, `<:`, `>:`).
* `offset_left` / `offset_right` (pt) narrow the whole chord grid; section
  boxes and text stay at the margin, floats move into the freed space.
* Vertical rhythm: chord rows are 62.7 pt apart at M (54 at S, 46 at XS, 74
  at L, 85 at XL). A row with push, volta, repeat-count, annotation, fermata
  or `fine` gets more
  room above it, less directly after a title or text; lanes overlap rather than
  stack, inline diagrams add their height, and a mark never reaches the row
  above. Text lines have a fixed pitch; an empty source line between two text
  lines adds half a line; `-` blank lines a little more. TAB*n* rows use thin
  black lines at a fixed pitch, rulers a full-page-width line whose
  dash/round-dot pattern scales with the width digit.
* A chart that would spill over a page (between explicit `+` breaks) uses one
  tighter row pitch for the whole document, down to about 40 pt at M, the
  widest at which everything fits. If even that does not fit, the pitch stays
  at its default and pages break where the next block does not fit.
* With `keep_sections`, a section (title or boxed / delimiting float, up to the
  next one or a `+` break) that would split but fits on one page starts on the
  next page. A longer one still splits, never leaving its title behind alone.
* Chords are **left aligned** by default; centre and right are settings.
* Bar lines are drawn as thin vertical strokes. A double bar is always two
  thin strokes (thin + thin); section doubles sit closer than `||` ones.
  `fine` draws a thin stroke before the ordinary bar line.
* A `=` title puts a double bar at the end of the chord row before it and at
  the start of the next chord row. Rows inside the section end with a single
  bar line (split visual rows keep their continuation line). A `:` title draws
  no bar and ends a `=` section without closing it. An explicit `||` forces a
  double bar at that boundary.
* There is **no automatic start or final bar line**. The chart starts with a
  single bar (double only for `=`); the last row ends with a single bar line.
* Repeat section `( … )` draws a repeat-start (`|:`) / repeat-end (`:|`) bar
  line plus its count at the closing bar. With endings (`1.`, `2.`, `1.-3.`)
  every ending but the last closes with `:|`; the last ending closes with a
  plain bar. Chords keep a small gap before the `:|` dots.

### 5.3 Symbols
Diamond, fermata, segno, coda, `fine`, D.C./D.S. text, repeats (`x2`), simile
marks, volta brackets (one per ending, raised clear of the chords, with
its own left hook, the label inside under the line, and the right end open
before the bar line) with `1.` / `2.` labels, pushes (`<`), ties (`^`),
strokes (`,`, beat slashes), rests (`r1`…`r16`, dotted), annotations in
quotes (small italic text above the chord). Diamond, fermata and push glyphs
sit above the chord and add no big band to the row. Simile marks are vector
glyphs scaled with the chord size; `%%` is one glyph on its shared bar line.
Annotations keep their size and may run past bar lines; one wraps, with a
hanging indent, only before the next annotation, D.C./D.S. text or page edge
(unless not even a word would fit)
(Tier 4.3). Signs above the chord and
simile marks keep the preset size when a bar's chords shrink.
Marks above a row never cover each other: segno/coda, repeat count, end text,
annotation, volta, float and diagram, in that order, each moves up past what
is already there (or above the chord), and the row moves down to clear the
title or text above.

### 5.4 Colours
`p1`–`p9` apply the palette colour to the next chord only; `P1`–`P9` keep it
active, across lines, until another one or `P0` (default foreground); the
marker may stand on its own line. That lasting colour also colours section
title text (not the box). Custom: `P1 #f53497`,
`P1 yellowgreen`.  Palette (observed):
`1 #bf0d0d  2 #4f8d08  3 #2b4d8d  4 #ff5e00  5 #5acb65
 6 #4169e1  7 #fec405  8 #c4ea70  9 #82bfe0`.

With `color_chords` (`--color-chords`, off by default) every distinct chord
without a `pN` mark gets its own colour, in order of first appearance, also on
its diagram dots, `//` titles and `{...}` alternates. A#/Bb count as one chord, a slash bass makes
another; 12 colours, then they repeat.

### 5.5 Chord diagrams
* A `//` line **draws a row of diagrams** at that point in the chart, left to
  right, up to five per row (a longer line wraps). Each entry is either a
  definition `NAME frets[fingering]` or a bare chord name, which is drawn from
  the dictionary: `// C G D`, `// C C' x35553x12341`.
* Frets are one character per string (4 or 5 for a bass neck): `0`–`9`,
  `a`–`f`/`A`–`F` for frets 10–15, `x`/`X` = muted. The optional fingering has one character per string:
  `0` (none), `1`–`4`, `t`/`T` = thumb, `x`/`X` = muted (printed as `X`).
* Slash count sets visibility and scope: `//` draws and defines for the whole
  chart, `///` defines for the whole chart without drawing, `////` draws and
  defines from that point on, `/////` defines from that point on without
  drawing. A later definition of the same name replaces an earlier one only
  from that point on.
* A chord name may carry voicing marks `'`, `''`, … (`D'`). The mark selects a
  separately defined diagram; the chart shows the chord without the marks.
* `..` before a line ⇒ show diagrams for that line; `.` after a chord ⇒ show
  that chord's diagram. A chord with no definition and no dictionary entry
  shows no diagram (never a different chord). Only the viewer's tapped-chord
  popover falls back to a simpler shape, and names it.
* Drawing: portrait grid (fret spacing 1.5x string spacing, constant string
  spacing), strings thinner from the bass, 3-5 fret rows from the nut when
  every fret is <= 4, else from `min(lowest fretted, highest - 2)`; a nut only
  when every fret is <= 4, otherwise a roman position label beside the row of
  the bass-most fretted string; strings that share a finger at one fret are
  joined by a barre.
* Inline diagrams have one size and start 65 pt above the chord baseline (higher
  over a volta, annotation or mark), 14 pt into the bar or split part; the row
  grows by at least 40 pt. They may overhang a narrow slot.
* `//` rows: five per row at a 114 x 85 pt pitch (deep shapes get a taller
  row), titled with the literal name centred above the grid.
* The `chord_legend` option (off by default) draws a strip under the header of
  each chart's first page: one named diagram per distinct chord in the bars and
  above the words (not the `{...}` alternates), in order of first appearance,
  found as for inline diagrams (so after transposition and capo shapes). It wraps as needed; a chord with no shape is
  left out and named in a warning, and nothing is drawn when diagrams are off.
  Nashville labels follow `[key]` lines, as in the bars.
* Without a diagram mark, `C7'` .. `C7'''` draw 1-3 small asterisks above the
  chord.
* Dictionaries: guitar, ukulele, mandolin, DADGAD guitar (generated shapes
  only). Each covers 12 roots × 10
  common qualities (major, `m`, `7`, `m7`, `maj7`, `6`, `m6`, `sus2`, `sus4`,
  `m7b5`). Curated shapes win where they are valid; a deterministic low-position
  search fills gaps and replaces voicings that contain non-chord tones.
* `bass` (EADG) and `bass5` (BEADG) draw the chord tones as a one-octave
  arpeggio, dots marked `R`, `3`, `5`, `7` (`6`, or `2`/`4` for sus; extensions
  left out). A slash note is lowest, marked `/` if not a chord tone. 4 or 5
  character definitions are marked the same way; other lengths are ignored.
* A diagram displays fingering numbers when the definition (or guitar
  dictionary entry) provides a fingering string (Tier 4.5).

### 5.6 Lyrics page & compilation
* Lyrics page: markdown subset (`#`..`####`, `*italic*`, `**bold**`,
  `***both***`, `---` rule, `>` blockquote, `+` page break). Font auto-scaled.
* Compilation: several charts + optional lyrics + TOC in one PDF.
* Contents page (`--toc`, two or more charts): in front of the book, one
  clickable line per chart with title (else file name), artist, key as printed
  and first page, numbered like the footers. Long lists continue on further
  contents pages.
* A set exported from the editor: optional cover page (set name, short rule
  and song count, no footer), optional contents page (number, title, key as
  written on the sheet, page; each row links to its song; in set order the
  set's breaks are headings between the rows), and every song from a new
  page; optional odd-page starts insert a blank white page (no footer) when a
  song would otherwise start on an even page. The cover, contents and blank
  pages count in the page numbers. The PDF outline lists the songs, their
  sections beneath.

---

## 6. Conformance and output requirements

### 6.1 Corpus

`examples/corpus/` holds at least 15 complete charts, including:

* 12-bar blues and a jazz standard with long/altered chords;
* a 40-bar pop song with repeats, voltas and navigation;
* a gospel chart with split bars and annotations;
* a chart with lyrics and two/three-column text;
* a capo chart, a German-note chart and an NNS-friendly chart;
* a landscape chart and charts covering rests, metre changes, TAB rows,
  rulers and page breaks.

A chart may declare compile options in an ordinary comment::

    # chordc: {"note_reading": "german", "note_writing": "german"}

The parser ignores the comment; the example sweep and the golden tests read
it, so German reading, `nns` and landscape are exercised on real charts
instead of a second options file.

Every corpus chart is part of the golden snapshots and the `check_layout`
sweep at M, S and XS, and must compile without warnings under its declared
options.

### 6.2 Output quality

* Navigation markers attach to the correct bar; repeat `xN` labels are centred
  above the closing bar line and reserve their own vertical lane (Tier 4.1).
* Segno and coda are vector glyphs (Tier 4.2).
* Annotations stay with their chord on split bars and across wrapped rows
  (Tier 4.3).
* Letter, Legal and landscape are tested, not merely accepted (Tier 4.4).
* Diagrams cover 12 roots × about 10 qualities per dictionary and can show
  fingering numbers (Tier 4.5).
* Bars are fitted one at a time inside equal-width cells (§5.2). A source line
  with more than 16 bars is split into visual rows first. Text
  wraps only when it is wider than the available width; the corpus sweep and
  snapshots are the evidence (Tier 4.6).
* Performance is audited over every example and corpus chart: each compiles
  under 300 ms, and the two headline charts stay within 1.2× their recorded
  Tier 0 baselines (`01-basic`, `06-stress`). The check is repeatable with
  `pytest tests/test_performance.py` (Tier 4.7).

### 6.3 Tier → SPEC map

| Tier item | Spec |
|---|---|
| 2.2 footer date | §5.1 |
| 2.4 spaced split bars | §1.1 |
| 2.5 definition lines | §5.5 |
| 2.6 corpus | §6.1 |
| 3.1 floats | §1.2 |
| 3.2 `||` | §1.1 |
| 3.3 `%n` | §1.1 |
| 3.4 `NC` | §1.1, §2 |
| 3.5 rests | §1.1 |
| 3.6 per-bar time signature | §1.1 |
| 3.7 optional chord | §2 |
| 3.8 diamond / fermata | §1.1, §5.3 |
| 3.9 push / tie / stroke | §1.1, §5.3 |
| 3.10 lowercase minor, `mi`/`min`, German | §2 |
| 3.11 TAB / RULER | §1.1 |
| 4.1 navigation placement | §3, §6.2 |
| 4.2 vector segno | §3 |
| 4.3 annotation placement | §5.3, §6.2 |
| 4.4 paper sizes | §5.1, §6.2 |
| 4.5 diagram coverage | §5.5, §6.2 |
| 4.6 autofit audit | §6.2 |
| 4.7 performance | §6.2 |
