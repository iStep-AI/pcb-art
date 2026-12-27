# Changelog

## 0.1.0 (2026-12-27)
- First release: the `logo-to-pcb` skill.
- Logo (PNG, JPG, SVG) in; Gerber X2 + Excellon drill zip, front and back previews, order settings and `summary.json` out.
- Gold ENIG or HASL art, six mask colors, silkscreen text, two-tone logos, three decoration styles.
- Built-in design-rule check on the generated files. A failing board is named `...-DRC-FAIL.zip` and is never called fab-ready.
- 26 offline tests.
- An art board, not a working circuit. Run the fab's own upload check at order time.
