# Lab notes

- Smaller local models (8B at 32K context) ran but did not confirm any findings in our runs. Moving to a Qwen3 14B model at 16K context produced the three confirmed findings.
- Keep the task scope tight: list the exact pages and parameters, and say "do not touch any other host".
- The task API counter can lag; always check the Findings tab itself.
- If the model writes report text in another language, edit the report or regenerate it before recording.
- Never record credentials on screen. Blur or cut any sign-in segment before publishing.
