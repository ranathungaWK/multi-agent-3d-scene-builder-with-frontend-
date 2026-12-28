# Multi-agent 3D scene builder, with a web app

Type a sentence and get one clean, printable 3D model. A team of open-weight Qwen agents plans, models, places and
inspects the scene. Plain code measures the result, and no model can overrule it.

```bash
uv run scene-builder-web
```

![The web app: the finished scene, its measured checks and the download button](docs/images/app_scene.png)

This is the version with a browser app. Everything also works in the terminal: `uv run scene-builder run "..."`.

## From a new computer to the first STL

You need an [OpenRouter](https://openrouter.ai/) key and about 2 GB of free disk space. No GPU is needed.

1. **Install [uv](https://docs.astral.sh/uv/getting-started/installation/).** It also installs the right Python version.
2. **Get the code and its packages:**
   ```bash
   git clone https://github.com/ranathungaWK/multi-agent-3d-scene-builder-with-frontend-.git
   cd multi-agent-3d-scene-builder-with-frontend-
   uv sync
   ```
3. **Add your key.** Git ignores the file `.env`:
   ```bash
   cp .env.example .env      # then open .env and write your key after OPENROUTER_API_KEY=
   ```
4. **Set up the sandbox**, the locked box in which AI-written code runs:
   - **Linux:** `sudo apt-get install -y bubblewrap libgl1 libx11-6`
   - **macOS and Windows:** start Docker Desktop, then run `uv run scene-builder setup-docker` once.
5. **Check it, then build:**
   ```bash
   uv run scene-builder check-sandbox
   uv run scene-builder-web          # opens http://127.0.0.1:8000 in your browser
   ```
   Or without a browser:
   ```bash
   uv run scene-builder run "A 20 mm cube with a 10 mm round hole through it from top to bottom, on a 40 × 40 mm base"
   ```

The last lines of the output show where `scene.stl` and `report.html` are. Open the report in any browser to turn the
model, and to see every check, every image the vision model saw and every step of the agents.

<details><summary><b>Ubuntu 23.10 and newer: "no safe sandbox"</b></summary>

These versions block a feature that bubblewrap needs. Either use Docker (`uv run scene-builder setup-docker`), or allow
the feature for bubblewrap only:

```bash
printf 'abi <abi/4.0>,\ninclude <tunables/global>\nprofile bwrap /usr/bin/bwrap flags=(unconfined) {\n  userns,\n}\n' | sudo tee /etc/apparmor.d/bwrap
sudo apparmor_parser -r /etc/apparmor.d/bwrap
```

If no sandbox works, the program stops. It never runs AI-written code without one.
</details>

## The web app

| What you want | Where |
|---|---|
| Build a scene | Write it on the start page and press Enter |
| Choose the team, limits, a name or an injected fault | **Options** under the text |
| Use one of the eight test prompts | **Try an example**. The model beside it shows the finished result, and the dots on the right show other scenes |
| Follow the agents | The scene page updates by itself: who works, why, and each object as soon as it is built |
| Stop, and continue later | **Stop**, then **Resume**. Finished steps are not repeated |
| Look at the result | Turn it, click an object to see its measured size, look inside with a cut, hide objects, or show the final joined file |
| See the proof | **Checks**, **Steps**, **Images** (what the vision model saw) and **Calls** (every model call) |
| Download | The scene, every object, the plan, the report, the checks and the trace |
| Ask something | A question or unclear text gets an answer, and nothing is built |
| Change a scene | **Describe a change** below the model. Untouched objects keep the same file |
| Test the sandbox, set up Docker, check the key | **Settings** |
| See if the team was worth it | **Comparison** |

The server runs only on your computer (`127.0.0.1`) and has no login. Your key is never sent to the browser. Use
`--port 8001` if the port is taken, and `--no-browser` if no window should open.

## Terminal commands

| What you want | Command |
|---|---|
| Build a scene | `uv run scene-builder run "..." --name my_scene` |
| Change an earlier scene | `uv run scene-builder run --edit my_scene "make the lamp 10 mm taller" --name my_scene_2` |
| Continue after a crash | `uv run scene-builder resume my_scene` |
| Break it on purpose | `uv run scene-builder run "..." --inject-fault float` (or `tear`, `missing`, `api`) |
| Set limits | `--max-cost 0.10 --max-steps 60` |
| Repeat the eight prompts | `uv run python scripts/run_test_prompts.py --again` |
| Repeat the four faults | `uv run python scripts/run_injected_faults.py --again` |
| Repeat the comparison | `uv run python scripts/run_comparison.py` |
| All offline checks and tests | `scripts/check_code.sh` (only tests: `uv run pytest`). The browser tests need `uv run playwright install chromium` once |

## How it works

```mermaid
flowchart LR
  P[Prompt] --> RR[Request reader]
  RR -- a scene --> S{{Supervisor}}
  RR -- a question --> AN[Answer, nothing is built]
  S --> PL[Planner] & C[CAD modeller] & O[Organic modeller] & A[Assembler] & V[Visual critic] & AU[Prompt auditor]
  C -- code --> B[(Sandbox)]
  B & O --> K[Checks by code]
  A --> K
  K -- results --> S
  V & AU -- faults --> S
  S -- everything passed --> R[scene.stl + report]
```

The request reader makes one cheap call before any work. It answers questions, and puts requests with spelling mistakes
or in another language into correct English.

After every step the supervisor sees what is built, what failed and what is possible, then chooses who works next.
Code refuses choices that cannot work, such as finishing while a check fails. Only the object that failed is rebuilt.

## Where to find things

| Folder | Content |
|---|---|
| `src/scene_builder/` | The program. Each folder inside has a short README. Start at `main.py`, or at `web/server.py` for the app |
| `runs/` | Saved results of the eight prompts and the four injected faults |
| `comparison/` | Results of the 54 comparison runs. The table is in [docs/COMPARISON.md](docs/COMPARISON.md) |
| `docs/` | [Design note](docs/DESIGN_NOTE.md), [security](docs/SECURITY.md), [QA report](docs/QA_REPORT.md), [plan](docs/PLAN.md) |
| `tests/` | Tests, all offline |
| [LICENCES.md](LICENCES.md) | Every model and tool with its licence |

In each run folder: `scene.stl`, `objects/` (one STL each), `checks.json` (every measured result), `images/` (what the
vision model saw), `trace.jsonl` (every model call with reason, tokens, cost and time), `report.md` and `report.html`.

## Test a scene with your own code

All sizes are in millimetres, and any program that reads STL works. For example, `uv run python my_check.py runs/prompt_1_cube/scene.stl` with:

```python
import sys, trimesh

mesh = trimesh.load_mesh(sys.argv[1])
print("closed:", mesh.is_watertight, "surfaces:", mesh.body_count, "size:", mesh.extents.round(2))
```

Expect one surface. Only something hollow and closed has more: prompt 7 has two, the outside of the box and the space inside it.

Exit codes of the program: 0 everything passed, 1 a scene with open problems, 2 wrong input or no connection, 3 the text was
no scene and got an answer.
