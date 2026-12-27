---
type: llm
---

PASS if the response asks for the logo file plus the board width and solder mask color in a single short message, offers defaults (about 100 mm wide, green mask, gold finish) so the user can just say "defaults", lists the available mask colors, and then stops to wait.
FAIL if it asks a long list of separate questions (more than about 4), starts generating without a logo, or skips asking for the logo and size entirely.
