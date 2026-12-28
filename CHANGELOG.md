# Changelog

## v0.2.2 (2026-12-28)

- **Sheet options** has the remaining compiler settings, including a diagram instrument, Nashville numbers (1 4 5 or I IV V), German notes (H and B), grid offsets, one-page fitting, lyrics size and the footer page numbers.
- Fixed: German minor keys such as `Bm`, Nashville numbers with German notes, and diagrams still drawn with the instrument set to None.
- Simpler appearance settings: **System**, **Light** or **Dark** and eight accent colours, in place of custom themes.
- **Demo sheets**: five charts that show everything chordc can do, in place of the single sample. Nothing is added to your library until you save one, and a bar above an open demo steps to the previous or next one.
- **Export as one PDF** and **Print set** ask for a cover page, a clickable contents page and starting each song on an odd page, and remember your choices. A compilation also has these buttons above its chart list.
- Rename and delete folders from the home screen.
- Fixed: `[ C G ]` with spaces keeps its closing bracket, `C△` means Cmaj7, chords in `[C G]` follow when you transpose the chart text, and `To Coda` or `D.C.` no longer touches the text line above it in large print.

## v0.2.1 (2026-12-25)

- A simpler loading screen.
- This changelog as a web page, linked from the start page and **Settings → About**.
- A [beta site](https://mikavanoverveldt.github.io/chordc/beta/) with the newest version; it keeps its own charts, but Google Drive is shared.

## v0.2.0 (2026-12-25)

### Changed (check existing charts)
- Capital `R2`, `R4`, `R8`, `R16` are now multi-bar rests. For half, quarter, eighth and sixteenth rests, write a lower-case `r`.
- A line starting with `~` is now a lyric line with chords above the words.

### Notation
- Lyrics with chords: `~ [Am]Morning [G]light`. Repeat an earlier section with `@Chorus` (`@Chorus +2` changes key, `@Chorus chords` drops text).
- Dynamics and hairpins: `!ppp` to `!fff`, `!fp` and `!sfz`; `!<` crescendo, `!>` diminuendo, `!end` stops one.
- Accents and band cues: `!accent`, `!marcato`, `!stacc`, `!stop`, `!choke`, `!fill`, `!build`, `!break`, `!hits`, `!"drums out"`.
- Labelled brackets over bars (`!span"solo"` … `!endspan`) and alternate changes above a bar (`Cmaj7 {Em7_A7}`).
- Rhythm slashes (`!rhythm"8 8 4 r4 4"`), strum patterns (`STRUM D - D U`) and multi-bar rests (`R8`).

### Sheets and export
- Under the header: a song map (`map: auto`), a key/time/feel/capo line, and diagrams of the chords in the song.
- Bar numbers, rehearsal letters, and a copyright/CCLI line (`copyright:`, `ccli:`).
- Large print sizes L and XL, fill the page, keep sections together, and page turn cues.
- Simplified beginner chords, a colour per chord, and bass fretboard diagrams (4 or 5 strings).
- A chart can keep its own paper, size and font settings, so it prints the same everywhere.
- Export a MIDI backing track or a text file, or copy the chart as aligned text for chat or mail.
- Contents page for a book of several charts (`--toc`).

### Editor
- `F1` or `Ctrl+Shift+P` lists all commands; `Ctrl+Shift+O` lists sections to jump, move or duplicate.
- Rename a chord everywhere (`F2`), move chords a semitone (`Ctrl+Alt+Up`/`Down`), comment out lines or sections (`Ctrl+/`).
- Chord suggestions follow your chart and key; type chords by degree (`Alt+1` to `Alt+7`) or turn numbers into chords and back.
- Hover a chord to see its notes and shape; `Alt`+click to hear it.
- Click a chord or text on the preview to select it in your chart.

### Library and sets
- Search inside lyrics and section titles, or by progression in any key (`chords: 4 5 3m 6m`).
- Mark favourites, add tags, see recently played songs, and fill in missing keys.
- Put a set in running order, with set breaks and encores.
- See song and set lengths.
- Export or print a whole set as one PDF, or print a one-page stage set list.
- Back up the whole library to a zip and restore it.

### Reading and playing
- `Ctrl+K` finds any song from anywhere.
- Page turns continue into the next song; a line under the sheet shows what is up next.
- The next and previous songs are prepared in advance, so switching is immediate.
- Dark stage mode (`N`), two pages side by side (`2`), and half-page turns.
- Full screen (`F`) for the stage: only the sheet shows; page turns still work, `Esc` or holding the lock leaves.
- Buttons to jump to a section; tap a chord to see its shape.
- Press the key name for a starting chord or drone (`start: E4` for a single note).

### Website
- The website works offline after the first visit and can be installed as an app.
- Google Drive storage on the website.
- Faster start-up and faster Google Drive loading, plus a privacy page.

## v0.1.0 (2026-12-24)

- First release.
