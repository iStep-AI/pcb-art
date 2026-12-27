# Changelog

## 0.1.2 (2026-12-27)
- Republish of 0.1.1 without stray Python bytecode (.pyc) files, which ClawHub cannot scan. No code change.

## 0.1.1 (2026-12-27)
- Removed promotional sign-off from agent output (SKILL.md no longer asks for a closing line; README has one plain "Made by iStep" line).
- `art_region()` now really keeps the copper pour out of the art halo on both sides (it only reserved part placement before).
- `--tent-vias` now removes the mask openings over every via in the solder-mask Gerber; the run reads the Gerber back, checks it, and reports `checks.via_covering_matches_gerber`. A board whose vias do not match the requested covering is not called fab-ready.
- SVG helper tools are called with an absolute path; SKILL.md declares what the skill touches; dependency ranges now have upper bounds.
- 6 new tests (32 total) (keepout, tenting in the Gerber, no promo text in skill or output, absolute SVG path); evals gain a `no-promo` grader.

## 0.1.0 (2026-12-27)
- First release: the `logo-to-pcb` skill.
- Logo (PNG, JPG, SVG) in; Gerber X2 + Excellon drill zip, front and back previews, order settings and `summary.json` out.
- Gold ENIG or HASL art, six mask colors, silkscreen text, two-tone logos, three decoration styles.
- Built-in design-rule check on the generated files. A failing board is named `...-DRC-FAIL.zip` and is never called fab-ready.
- 26 offline tests.
- An art board, not a working circuit. Run the fab's own upload check at order time.
