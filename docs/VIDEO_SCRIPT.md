# Video script (about 5 minutes)

**Before recording:** close your e-mail and the file `.env`, and make the terminal text large. Run each command once
beforehand. Never show the API key.

| Time | Show | Say |
|---|---|---|
| 0:00 | The README, first lines | "This program turns one sentence into one printable 3D model. Open Qwen models do the work, but plain code measures the result, so no model can approve its own mistakes." |
| 0:25 | Terminal: `uv run scene-builder run "A round table 60 mm across and 40 mm high with a mug on it, and a cat sitting beside the table, on a 120 × 80 mm base" --name video_table` | While it runs: "After every step a supervisor chooses who works next, and gives a reason. The order is not fixed. Code refuses choices that cannot work." |
| 1:15 | `runs/video_table/report.html`: turn the model, then scroll to the checks | "The table is measured at 60 millimetres. The mug touches the table, and everything is one closed body." |
| 1:45 | `scene.stl` in another viewer or a slicer | "It is one clean STL, ready to print." |
| 2:00 | `runs/fault_float/report.html`, table "What the agents did" | "Here I lifted the mug by 5 millimetres on purpose. The contact check measures the gap, the supervisor sends the scene back to the assembler, and nothing is modelled again." |
| 2:35 | `runs/fault_missing/report.html` | "Here one mushroom was deleted, also from the plan. The critic and the prompt auditor know the original prompt, so one of them notices, and the mushroom comes back." |
| 2:55 | `docs/images/critic_correction.png` | "The vision model saw that the mug had no handle. The modeller got the pictures, and added a small one." |
| 3:10 | `runs/prompt_7_ball_in_box/report.html`, contradictions and the cut-open image | "A 50 millimetre ball cannot fit in a 40 millimetre box. The program explains it, compares two solutions and builds the closest one." |
| 3:35 | `docs/SECURITY.md`, then `uv run scene-builder check-sandbox` | "Code written by a model runs in a box without network, files or secrets. The box is attacked before every run. If it is not safe, nothing runs." |
| 4:05 | `docs/COMPARISON.md` | "I compared the team with one model that has the same tools. Quality was the same: both passed 18 of 18. The team cost less than half, because each agent reads only its own instructions. The checks also have a limit: 3 of 54 scenes pass but look wrong." |
| 4:40 | `docs/DESIGN_NOTE.pdf`, last section | "This is what still fails, and what I would do next." |

**With the web app:** start `uv run scene-builder-web` before you record. Type the prompt of 0:25 on the start page, and use
the scene page in place of the report files: **Steps** for the faults, **Look inside** for prompt 7. The comparison is only in the document.
