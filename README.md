# LUCEO-Mut · web test version (full prototype)

A browser version of the Figma prototype, with sound. Screens are pictures exported from Figma;
taps, state changes, timers and the "did it happen?" branch follow the Figma prototype links.
Bobby speaks with the computer's built-in voice as a placeholder.

## Running it on the test laptop

1. Copy the `app` folder to the laptop (no internet or install needed).
2. Open `app/index.html` in **Microsoft Edge** (best placeholder voices) or Chrome.
3. Wait for the pictures to load, press **Start**. It goes fullscreen.

Facilitator keys: `Esc` menu (jump to a screen, voice, speed, subtitles, restart) ·
`R` say the screen again · `S` subtitles · `Backspace` back · `F` fullscreen.

Cushion parts still run in the Unity build: on a "Switch to the Unity build" screen, do that part in Unity,
then press "Continue".

## What Bobby says

- On arrival: the subtitle line from the screen's `notes · KEY` strip in Figma, otherwise the texts that have a 🔊 button.
- Tapping Bobby says the screen again. `build/bobby_places.json` holds his place per screen; a screen without an entry gets
  a small Bobby at the top right (`AGAIN`, exceptions in `AGAIN_AT`, both in `build.py`). Web only, Figma has no sound.
- A tappable picture with exactly one 🔊 inside also says that line when it is tapped (`add_picture_lines`).
- 🔊 buttons: replay their text (layer name `🔊 replay · <German line>`; `check_build.py` fails on English layer names). Praise toasts say their text when they pop in.
- Real recordings can replace the placeholder voice later (one audio file per line).

## Updating after design changes in Figma

The export is done with the Figma MCP (ask Claude: "re-export the web app"):

1. Run `build/extract_figma.js` in Figma (via `use_figma`) once per part (onboarding, hub, map, unity, l1, l3, m2, mw5, mw4, rev, v2, dl).
   It fills a temp page with picture sheets and the flow data. When only links or notes changed (art untouched),
   set `MANIFEST_ONLY = true` and download just the manifest.
   A layer whose visibility is bound to a prototype variable (the clouds and the worlds on the map) is exported as a second
   picture of the whole screen, shown while that variable is true.
2. Download the sheets as `build/full/atlas_<part>_<n>.png` and the manifest text layers as `build/full/manifest_<part>_<n>.svg`.
3. `python build/build.py` → writes `app/img/*.webp` and `app/manifest.js` (`--text-only` skips the images).
4. `python build/check_build.py`, then delete the temp page `_web export (temp)` in Figma.

`build/speech_de.json` holds Bobby's lines (from Simone's Drehbücher and her feedback); it overrides the subtitle line in the Figma notes.
Besides one line per screen it can hold a first-visit/returning pair, Bobby's reply to a choice (`"L3-01 | Selected=1"`)
and tap spots (`"HUB-02 | tap x,y,w,h"`), plus lines and tap spots that depend on a variable
(`{"while m1/map fog": …, "otherwise": …}`, `"HUB-MAP | while m1/map fog | tap x,y,w,h"`), and Bobby's reactions that the
Drehbücher mark "nach der Wahl / nach der Reaktion": `"CODE | after"` (after the child's first choice, press or tap; if the
answer itself leaves the screen, Bobby finishes first) and `"CODE | after all"` (once every tappable part was used). The
arrival line holds only the question or instruction. Its `_info` entry explains the format.
`"CODE | item: <layer name>"` names a thing to tap (the suitcase tools), and `"CODE | when <variable> = <value>"` is said once a
tap brings the variable to that value (all five steps of the path placed).
Dashes (–) are spoken as pauses.

## What's in it

Onboarding (A1–A3) → cave → map with the gate (HUB-MAP v3, Simone 26.11): gate closed while Lesson 3 is in progress,
gate glowing once it is done; tapping it opens the doors into the mountain world (HUB-MW: one mountain per challenge,
two still locked) → Module 1 Lesson 1 and Lesson 3 → Module 2 (presenting, worries before sleep, accepting mistakes)
+ all Unity hand-off screens. Simone's 26.11 v2 copies (section 915:9235) and Drehbuch-line screens (section 945:10911:
L3-19v2, M5-03v2/b/c, L3-20v2, the L3-21v2 path for each goal) are in the flow; the replaced originals, the first-round
"Simone feedback" screens and the old maps HUB-02/HUB-03 are in the menu only. Lesson 3 chapter 2 runs
L3-08b → the L3-09.1–.4 v2 chain → L3-10v2 → v2b → v2c (one fear thought each) → L3-11 (the original L3-09/L3-10 are kept, unlinked).
Fruits are the only reward (17 Dec 2026, they replace the Lichtpunkte). The top-bar counter on the cave, maps and A2 shows the
fruits collected (`harvest/points label`, live); only tapping fruit on the harvest screens changes it.
151 screens, 823 images (export 10 Dec 2026; map and hub again 12 Dec; onboarding, rev, v2 and dl again 17 Dec). Starts at A1.

Variables the web player follows: `m1/lesson 3 done` (gate), `m1/L3 chosen goal` (L3-20v2 → L3-21v2 path),
`m5/chosen worry` + `m5/chosen calm` (component pictures on M5-05v2 / M5-09v2),
`path/…` (L3-21v2: card n ↔ station n, steps placed) and `courage/…` (the three thoughts and the card counter).
These pictures follow a variable: the component variant is bound to it
(the exporter stores the binding as `bind` and each variant's value as `pv`). Figma allows only if/else in a
conditional and no nesting, so a choice between more than two screens is several separate if-checks in a row.

## Testing

- `python build/check_build.py` — static check: broken links, dead ends, unreachable screens, missing images,
  state changes without a target, unknown variables.
- `index.html?selftest` — plays 3 random walks by itself and writes the result into `<body data-selftest>`
  (works headless: `msedge --headless=new --virtual-time-budget=400000 --dump-dom "file:///…/index.html?selftest"`).

## Entrance animations

Each animated screen plays `app/video/<screen-id>.mp4` (its Figma timeline, recorded with `export_video`
from a temp page where interactive parts are hidden), then swaps to the sharp still picture.
Interactive parts on top replay their own Figma keyframes (opacity, move, scale) with the Web Animations API
(`lt` in the manifest). Facilitator menu: "Animationen beim Öffnen eines Screens" switches it all off.

A screen reached by a SMART_ANIMATE navigation (only the gate: "gate ready" → "gate opening") plays its video as the
transition itself: no crossfade, and its AFTER_TIMEOUT timers start once the video has ended, as in Figma.
`app/video/987-11366.mp4` was made frame by frame: 25 clones of "gate opening" with every layer interpolated from the
matching layer of "gate ready" (same name path + order among same-named siblings; ease in-out, 0.8 s; layers only in
"gate opening" fade in), exported at 1.5×, encoded at 30 fps with imageio-ffmpeg.

Re-recording: put screen clones (interactive parts hidden) 2×4 into grid frames on a temp page, export each grid
with `export_video` (1.5×, 30 fps), save as `build/video/raw_grid<n>.mp4` + `grids.json`, run
`python build/cut_videos.py`, then `python build/build.py --text-only`.

Real-time browser tests (headless Edge, from the folder): `python build/run_browser_test.py motiontest|selftest`,
`python build/flow_test.py` (clicks through the branch points: MW4 paths, break screens, Lesson 3 quiz feedback),
`python build/speech_test.py` (checks what Bobby says: first-visit greetings, replies to choices, tap spots, dash pauses),
screenshots mid-animation: `python build/shoot_motion.py <screen-id> …`.

## Limits
- Smart Animate between component states is a cross-fade, not a movement.
- Animations inside interactive components (e.g. the feeling-wave line drawing itself) aren't replayed.
