<p align="center">
  <img src="assets/demo.png" alt="iStep logo and a generic bolt as PCB art, front and back, rendered from the Gerber files" width="100%">
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#try-it">Try it</a> ·
  <a href="#limits">Limits</a> ·
  <a href="https://istep.dev">iStep</a>
</p>

<p align="center">
  <a href="https://github.com/iStep-AI/pcb-art/actions/workflows/test.yml"><img src="https://github.com/iStep-AI/pcb-art/actions/workflows/test.yml/badge.svg" alt="tests"></a>
  <img src="https://img.shields.io/badge/Claude-skill-C6FF3D?labelColor=07080B" alt="Claude skill">
  <img src="https://img.shields.io/badge/OpenClaw-ClawHub-C6FF3D?labelColor=07080B" alt="OpenClaw ClawHub">
  <img src="https://img.shields.io/badge/license-MIT-C6FF3D?labelColor=07080B" alt="MIT license">
</p>

# iStep Logo to PCB

**Turn any logo into a real circuit board you can order.** Gold ENIG copper art, colored solder mask, white silkscreen, a believable sea of traces and chips around it, and fab-ready Gerbers. Free, MIT, by [iStep](https://istep.dev).

*Both boards above are real output of this skill (iStep's own logo, and a bolt drawn for the test). The images are rendered back from the Gerber files, not mocked up.*

What you get from one command:

- `name-gerbers.zip`: Gerber X2 + Excellon drill, standard file names JLCPCB and PCBWay accept.
- `preview-front.png` and `preview-back.png`: photoreal previews composited from the Gerber files themselves, "what you see is what the fab builds".
- `order-settings.md`: the exact options to pick at JLCPCB (and the PCBWay equivalents), plus a price range labeled as an estimate.
- `summary.json`: everything above in machine-readable form.
- A built-in **design-rule check** that re-reads the generated files. If anything breaks the rules, the zip is named `...-DRC-FAIL.zip` and nothing is called "fab-ready".

**This is an art board, not a working circuit.** The traces, vias and chips are decoration with no electrical function. Do not put it in a product that has to work.

**Run the fab's own upload check at order time.** Our design-rule check is ours, not the fab's. JLCPCB and PCBWay each check your files when you upload them and show a preview. Read that preview and fix anything they flag before you pay.

## Install

**Claude.ai** (Pro, Max, Team, Enterprise; code execution on)
1. Download `logo-to-pcb.zip` from the [latest release](https://github.com/iStep-AI/pcb-art/releases/latest).
2. Go to **Settings → Capabilities → Skills → Upload skill** and pick the zip.
3. Start a chat, attach your logo and say *"Turn this into a PCB art board, 100 mm wide."*

**Claude Code**

```
/plugin marketplace add iStep-AI/pcb-art
/plugin install pcb-art@istep-pcb-art
```

**OpenClaw** (from [ClawHub](https://clawhub.ai))

```
clawhub install @istep/logo-to-pcb
```

**Any agent that reads skills** ([skills.sh](https://skills.sh))

```
npx skills add iStep-AI/pcb-art
```

Then install the Python packages once (Python 3.9+; macOS and Linux tested, Windows best effort):

```
pip install -r skills/logo-to-pcb/requirements.txt
# or: pip install numpy opencv-python-headless scipy scikit-image shapely Pillow
# optional, for SVG logos: pip install cairosvg   (macOS also: brew install cairo)
```

If a package is missing the script says which one and prints the `pip install` line.

## Try it

Ask your agent: *"Turn this logo into a PCB art board, 100 mm wide, purple mask, with the text ACME LABS under it."* It asks one question at most (logo, width, color; every answer has a default), runs, and shows you the front and back.

Or run the script yourself:

```
python3 skills/logo-to-pcb/scripts/logo_to_pcb.py skills/logo-to-pcb/assets/examples/bolt.svg \
    --width-mm 90 --mask purple --text "VOLT WORKS" --out out/
```

| option | what it does |
|---|---|
| `--width-mm N` | board width; height follows the logo's aspect ratio (default 100) |
| `--mask green\|black\|purple\|blue\|red\|white` | solder mask color (white mask gets black silkscreen) |
| `--finish enig\|hasl` | gold or silver-tin exposed metal |
| `--text "..."` | one line of silkscreen under the logo (auto-sized, wraps to two lines) |
| `--style minimal\|circuit\|dense` | how much fake circuit surrounds the logo |
| `--seed N` | same seed, same board; change it for a different layout |
| `--tones auto\|1\|2` | two-tone logos: wordmark in white silk, shapes in gold |
| `--invert`, `--threshold N` | if the logo was detected backwards |
| `--tent-vias`, `--no-holes`, `--qty N`, `--name` | order-sheet and finishing options |

Exit codes: `0` fab-ready, `1` generated but the check failed, `2` bad input, `3` missing packages.

## How it works

1. **Find the logo.** Transparent PNGs use the alpha channel. Opaque images get the background from the image border and the logo is whatever differs from it, so dark-on-light, light-on-dark and colored logos all work. A two-tone logo is split with k-means in Lab color: the highest-contrast tone becomes silkscreen over copper (ringed by an exposed metal trace), the rest becomes exposed gold, and if the gold parts differ in brightness the hatch density in copper follows it (that is how the iStep steps get their gradient).
2. **Make it buildable.** The art is scaled to the board at 40 µm per pixel, features thinner than 0.2 mm are removed and hairline gaps closed, and anything it changes is reported as a warning with a board width that would keep the detail.
3. **Draw real layers.** Top and bottom copper, mask openings, silkscreen, drills and outline are separate bitmaps. A circuit generator (QFP/QFN/BGA/SOIC footprints, escape routing at 45°, buses, vias, a stitched ground pour) fills the free space. The back gets a cross-hatched pour with the logo inlaid, mirrored so it reads correctly when you flip the board.
4. **Write the files, read them back, check them.** Gerber regions and Excellon are written, then rasterized again from the files, compared to the design, and run through the DRC: copper trace and space 0.15 mm, silk stroke 0.15 mm, drill 0.3 mm, annular ring 0.10 mm, copper to edge 0.3 mm, hole spacing. The previews are rendered from that readback.

## Privacy

Everything runs locally. The logo, the output and the checks never leave your machine, and the scripts make no network calls. (`verify_gerbers.py` and the order sheet are text and local too.) Only order boards from logos you have the right to use.

## Limits

- The board outline is a rounded rectangle, not the logo's shape.
- Rules assume a standard 2-layer 1 oz process (JLCPCB/PCBWay). Another fab may have bigger minimums.
- The raster rule check works at 0.04 mm per pixel with a half-pixel tolerance (0.02 mm), so a 0.15 mm rule fails anything under about 0.13 mm. That sits just above JLCPCB's own 0.127 mm minimum, but it is not the fab's CAM.
- We have not sent these exact files through a fab's CAM. They open cleanly in an independent parser (`scripts/verify_gerbers.py`, gerbonara), but **run the fab's own upload check and read its preview before you pay**.
- Price numbers are rough estimates, not quotes.
- Fine logo detail below 0.2 mm is removed. Boards under 20 mm or over 300 mm wide (or taller than 300 mm) are refused.
- Silkscreen text uses a system bold font; if none is found it falls back to Pillow's built-in font with a warning (set `PCBART_FONT=/path/to/bold.ttf` to choose one).

## Tests

```
python3 -m pytest -q
# or: python3 -m unittest discover tests -v
```

32 offline tests: Gerber and Excellon format checks, the DRC catching a deliberately too-thin trace, inverted/transparent/colored logos giving the same mask, and an end-to-end run whose Gerber outline matches `--width-mm`, the art keepout really excluding pour, `--tent-vias` really removing the via mask openings from the Gerber, and no promo text in the skill or its output. They skip with a clear message if the packages are not installed.

---

Made by iStep (https://istep.dev). Free, MIT.
