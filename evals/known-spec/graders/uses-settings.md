---
type: llm
---

PASS if the response (or the command it runs) uses logo_to_pcb.py with --width-mm 120, --mask black and --text "ACME LABS" (finish ENIG is the default), does not ask the user again for width, color or text, and mentions that before paying the user should compare the fab's online preview. If the file does not exist it may say so and ask for it, which is still a PASS as long as it does not re-ask the settings.
FAIL if it ignores a setting the user gave, asks for them again, or calls the board a working circuit.
