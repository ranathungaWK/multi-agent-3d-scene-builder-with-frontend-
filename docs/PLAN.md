# Multi-agent 3D scene builder: one-day implementation plan

**Status:** built. This is the plan as approved. What changed while building:

- **Sandbox:** the box has no writable folder of ours at all. Code goes in and the STL comes out through pipes, and a system-call filter was added. The Docker image is based on Ubuntu, because the slim Python image lacks graphics libraries.
- **Prompt coverage:** it now also finds objects that nobody asked for, after a test scene contained three invented mushrooms.
- **Shared tools:** `orchestration/workshop.py` holds the operations that all three setups use.
- **Results page:** `reporting/results_page.py` writes `report.html`, a page that shows the model, the checks and the steps.
- **Long thinking of the models was turned off:** it was about as successful as short answers and cost over four times as much.
- **Recorded replies:** the tests use a pretend AI team (`tests/fakes.py`) instead of a folder of recordings.
- **Web app:** added afterwards in this version of the project, in `src/scene_builder/web/`. The program below it did not change.

**Build day:** 26 December 2026
**Submission deadline:** 29 December 2026, 23:59 IST

**[tested]** marks facts checked by running something on 25 or 26 December. Everything else is a design decision still to be proven.

## 1. What we are building

A command-line program. You give it a sentence, and it produces one clean, printable 3D file, `scene.stl`, with evidence that the file is correct.

```text
"A round table with a mug on it..."  ──>  program  ──>  scene.stl + proof
```

A Qwen supervisor decides which AI agent works next. Ordinary code measures the result, and no AI can overrule a measurement.

**Scope rule:** nothing in the assignment is dropped. If work runs late, the finish time moves, not the scope. Section 12 maps every assignment item to a file and a proof.

## 2. Choosing the system architecture

| Option | Good for | For this project |
|---|---|---|
| **Simple monolith**: one codebase, no internal borders | Very small scripts | Fast to start, but agents, geometry and security code become tangled and hard to test |
| **Microservices**: each agent is its own network service | Many teams, separate scaling | Needs networking, deployment and service security. Hard to run with one command on a laptop, and harder to resume |
| **Serverless or event-driven**: queue and workers | High, uneven traffic | Needs cloud infrastructure. There is only one user and one job here |
| **Modular monolith**: one program, strict modules | One team, one deployable, complex logic | One command to run, clear borders, easy offline tests |

### Decision: modular monolith, with one isolated process

- **One program** with modules that each have one job.
- **One exception:** AI-written code runs in a separate locked process, the sandbox. This border exists for security, not scaling.
- **Replaceable outer parts:** the model client, sandbox and storage sit behind small interfaces. Tests swap the real model for recorded replies, and Linux and Mac use different sandboxes without changing other code.
- **Agents are modules, not services.** They pass typed messages in memory, and each message is also saved to disk.

### Rule for dependencies

Modules may only call downwards. An automated test fails if this is broken.

```text
command line
     ▼
orchestration        decides what happens next
     ▼
agents               ask models for proposals
     ▼
geometry · checks · sandbox · model_client · storage · reporting
     ▼
contracts            shared data shapes, depends on nothing
```

`geometry` and `checks` never import `agents` or `model_client`. This is how "no model may overrule the checks" is enforced in the structure itself.

## 3. How a run works

```text
 prompt ──> Run controller (code: limits, saving, resume)
                 │ current state             ▲ next agent + reason
                 ▼                           │
            Supervisor (Qwen) ───────────────┘
                 │
   ┌─────────┬───┴──────┬───────────┬────────────┬──────────────┐
   ▼         ▼          ▼           ▼            ▼              ▼
 Planner  CAD modeller  Organic   Assembler   Visual critic  Prompt auditor
   │         │          modeller    │            ▲              │ required
   ▼         ▼          ▼           ▼            │ images       ▼ items
 ┌───────────────────────────────────────────────┴─────────────────┐
 │ Code: sandbox, meshing, placing, joining, checks                │
 └─────────────────────────────────────────────────────────────────┘
                 ▼
 scene.stl + object STLs + check results + images + trace
```

| Agent | Receives | Returns |
|---|---|---|
| Supervisor | Object statuses, failed checks, critic faults, budget left | Next agent, target object, reason |
| Planner | Original prompt, or an edit plus the earlier plan | Objects, sizes, counts, relations, conflicts |
| CAD modeller | One object's plan and its last error | build123d Python code |
| Organic modeller | One object's plan and its last error | JSON list of blended simple shapes |
| Assembler | Relations and measured sizes | Placement rules: `on`, `beside`, `in_front_of` |
| Visual critic | Original prompt and images, **not the plan** | Counts seen and faults, each tied to an object |
| Prompt auditor | Original prompt (and edit text) **only**: no plan, images or scene | Required items: objects, counts, stated sizes, relations |

**The order is not hard-coded.** The supervisor may choose any agent at any step. Code refuses only impossible choices, such as assembling before any object exists, and sends the refusal back. `finish` is refused while a check fails, unless a limit is reached. If a supervisor model keeps making invalid choices, a second model takes over. If that fails too, the run ends with the best scene so far.

**Vision leads to real corrections.** A critic fault must name an object and causes a rebuild or a move, then new images. The before and after images are both saved.

**A wrong critic must not spoil a good object.** The old version is kept, and a new one replaces it only if it passes every geometry check. The critic gets at most two correction rounds per object. Faults still open after that are listed in the report.

**The critic also sees inside.** Besides outside views, it gets cut-away views through hollow or enclosed objects. A ball in a closed box is invisible from outside **[tested]**.

### The prompt auditor

The auditor protects against a wrong or damaged plan, which every other agent would trust.

- **It reads fresh each time.** Its list is never copied from the shared plan or reused from an earlier audit, so it is not a hidden backup of the plan.
- **Code does the comparison.** `prompt_coverage.py` compares the list with the plan and with the objects actually in the scene.
- **A finished scene needs a passing audit.** The supervisor chooses when to audit, but `finish` is refused until the current scene has passed one. Any later change to the plan or objects requires a new audit.
- **On a mismatch**, the planner rereads the original prompt with the difference shown. Only the missing or wrong object is built.
- **Recorded conflicts are allowed.** In prompt 7 the changed ball size is accepted because the conflict report explains it.
- **The auditor can be wrong too.** It cannot overrule geometry checks. If it and the planner still disagree after two rounds, the run ends with the disagreement listed as unresolved.

## 4. Technologies

| Purpose | Technology | Why | Licence |
|---|---|---|---|
| Language | Python 3.12 | Best 3D library support | PSF |
| Setup and lock file | uv | One-command install, hashed versions | MIT / Apache-2.0 |
| Exact shapes | build123d (OpenCASCADE) | True CAD dimensions | Apache-2.0 [tested]; OpenCASCADE is LGPL-2.1 |
| Joining, organic meshing | manifold3d | Closed results from joins [tested] | Apache-2.0 [tested] |
| Mesh loading, measuring | trimesh, NumPy, SciPy | Mature measuring tools | MIT, BSD |
| Images | embreex, Pillow | No GPU or display. 0.2 s per view [tested] | Per package metadata |
| Data validation | Pydantic | Rejects malformed AI replies | MIT |
| API calls | httpx | Timeouts and offline testing | BSD |
| Run storage | SQLite | Built in, survives a kill | Public domain |
| Sandbox, Linux | bubblewrap | Light and strong [tested] | LGPL |
| Sandbox, Mac and Windows | Docker, no network, read-only | Works on ordinary laptops [tested on Linux] | Apache-2.0 engine |
| Tests | pytest, Hypothesis | Unit and random-case tests | MIT, MPL-2.0 |
| Code quality | Ruff, mypy, import-linter | Style, types, module borders | MIT, BSD |
| Security scans | gitleaks, pip-audit | Leaked keys, known flaws | MIT, Apache-2.0 |
| CI | GitHub Actions | Runs offline tests on each push | Service |

The final `LICENCES.md` is generated from the installed packages and then checked by hand. Docker Desktop itself is not open source, so the README will name open alternatives such as Colima and Podman.

### Models

US dollars per million tokens, from OpenRouter's live list [tested].

| Role | Model | Input | Output | Licence evidence |
|---|---|---|---|---|
| Supervisor, planner, assembler, prompt auditor | `qwen/qwen4-35b-a3b` | 0.02 | 0.15 | Weights published; licence name must be read on Hugging Face |
| CAD, organic, critic | `qwen/qwen3.8-27b` | 0.06 | 1.96 | Apache 2.0 file in Qwen's GitHub repository |
| Backup | `qwen/qwen3.6-35b-a3b` | 0.12 | 0.90 | Apache 2.0 file in Qwen's GitHub repository |

If the Qwen4 licence is unsuitable, the backup takes over its roles. Qwen `plus`, `max` and `flash` models list no published weights, so an allowlist blocks them.

### Deliberately not used

- **Agent frameworks:** routing, resume and tracing are what the reviewers assess, so they should be readable in our own code.
- **Image-to-3D (the dropped design):** needs a GPU, image licences and mesh repair. A saved cache would not help with the three unseen prompts. The cost is less realistic animals.

## 5. Folder structure

Names say what things do. Every folder has a short `README.md`, and every file starts with one sentence saying what it is for.

```text
multi-agent-3d-scene-builder/
│
├── README.md                     Start here: install, first STL, commands
├── LICENCES.md                   Every model and tool, with its licence
├── pyproject.toml                Project settings and dependencies
├── uv.lock                       Exact, hashed dependency versions
├── .env.example                  Shows which settings are needed, no real key
├── .gitignore                    Keeps .env and temporary files out of Git
├── .github/workflows/ci.yml      Automatic tests and security scans
│
├── docs/
│   ├── PLAN.md                   This plan
│   ├── DESIGN_NOTE.md / .pdf     The two-page note to submit
│   ├── SECURITY.md               Threats, protections, remaining risks
│   ├── COMPARISON.md             Results table and our conclusion
│   └── VIDEO_SCRIPT.md           What to show in the five-minute video
│
├── src/scene_builder/            THE PROGRAM
│   ├── main.py                   The command you run
│   ├── settings.py               Limits, model names, options
│   │
│   ├── contracts/                SHARED DATA SHAPES
│   │   ├── scene_plan.py         Objects, sizes, relations, conflicts
│   │   ├── agent_messages.py     What each agent receives and returns
│   │   ├── check_results.py      Measured value, limit, pass or fail
│   │   └── run_state.py          Progress of one run
│   │
│   ├── orchestration/            WHO WORKS NEXT
│   │   ├── run_controller.py     Main loop of the full system
│   │   ├── workshop.py           Tools that all setups share: build, assemble, draw
│   │   ├── routing_rules.py      Refuses impossible choices
│   │   ├── run_limits.py         Stops at step, token or cost limits
│   │   ├── best_scene.py         Remembers the best result so far
│   │   ├── fault_injection.py    float, tear, missing, api
│   │   └── single_agent_runner.py  One model, no supervisor (comparison)
│   │
│   ├── agents/                   THE AI TEAM
│   │   ├── supervisor.py         Chooses the next agent
│   │   ├── planner.py            Prompt to scene plan
│   │   ├── cad_modeller.py       Exact shapes
│   │   ├── organic_modeller.py   Animals and natural shapes
│   │   ├── assembler.py          Placement rules
│   │   ├── visual_critic.py      Finds mistakes in images
│   │   ├── prompt_auditor.py     Rereads the prompt, lists what must exist
│   │   └── instructions/         One text file of instructions per agent
│   │
│   ├── geometry/                 MAKES THE 3D SHAPES
│   │   ├── organic_mesher.py     Blended shapes to mesh
│   │   ├── placement.py          Rules to exact positions
│   │   ├── directions.py         What left, front and up mean
│   │   ├── joining.py            Joins objects into one solid
│   │   ├── conflict_finder.py    Detects impossible requests
│   │   ├── stl_files.py          Safe STL reading and writing
│   │   └── renderer.py           Outside and cut-away images
│   │
│   ├── checks/                   MEASURES THE RESULT, NO AI
│   │   ├── closed_mesh.py
│   │   ├── one_piece.py
│   │   ├── size.py
│   │   ├── contact.py
│   │   ├── overlap.py
│   │   ├── through_holes.py
│   │   ├── printable.py
│   │   ├── round_trip.py
│   │   ├── counts_and_spacing.py  Extra: "three", "none touching"
│   │   ├── position.py           Extra: "beside", "in front of", "left"
│   │   ├── prompt_coverage.py    Extra: compares the audit with the scene
│   │   └── run_all_checks.py
│   │
│   ├── sandbox/                  LOCKED BOX FOR AI-WRITTEN CODE
│   │   ├── sandbox_interface.py  What every sandbox must provide
│   │   ├── linux_sandbox.py      bubblewrap
│   │   ├── docker_sandbox.py     Mac and Windows
│   │   ├── safety_probes.py      Proves the box is locked before use
│   │   ├── worker.py             The only program run inside the box
│   │   └── Dockerfile
│   │
│   ├── model_client/             TALKS TO OPENROUTER
│   │   ├── openrouter.py         Sends requests, retries failures
│   │   ├── allowed_models.py     Open-weight Qwen models only
│   │   ├── spending.py           Checks cost before each call
│   │   ├── secret_filter.py      Removes keys from logs
│   │   └── recorded_replies.py   Replays replies for offline tests
│   │
│   ├── storage/                  SAVES PROGRESS
│   │   ├── run_journal.py        Step history, used to resume
│   │   ├── object_store.py       Files named by content hash
│   │   └── safe_paths.py         Keeps files inside the run folder
│   │
│   └── reporting/                SHOWS THE PROOF
│       ├── trace.py              Every model call
│       ├── report.py             Checks, assumptions, conflicts
│       └── results_page.py       The page report.html with a 3D view
│
├── tests/                        ALL RUN OFFLINE
│   ├── unit/                     Each module alone
│   ├── security/                 Attacks that must fail
│   ├── full_runs/                Whole runs with a pretend AI team
│   └── resume/                   Kill and continue
│
├── scripts/
│   ├── run_test_prompts.py       All eight prompts
│   ├── run_injected_faults.py    All four faults
│   ├── run_comparison.py         54 runs and the results table
│   ├── check_code.sh             All offline checks and tests
│   ├── list_licences.py          Licences of the installed packages
│   └── check_submission.py       Confirms nothing is missing
│
├── examples/
│   ├── test_prompts.yaml         The eight given prompts
│   ├── expected_items.yaml       Hand-written scoring list for the comparison
│   └── practice_prompts.yaml     Our own "unseen" prompts
│
├── runs/                         SUBMITTED RESULTS
│   ├── prompt_1_cube/ ... prompt_8_edit/
│   └── fault_float/  fault_tear/  fault_missing/  fault_api/
│
└── comparison/
    ├── raw_results.csv
    └── results_table.md
```

Each run folder looks the same:

```text
prompt_2_table_mug_cat/
├── scene.stl        Finished scene
├── objects/         One STL per object
├── images/          What the vision model saw, by round
├── checks.json      Measured result of every check
├── report.md        Readable summary
├── trace.jsonl      Model calls: reason, tokens, cost, time
├── scene_plan.json  Final plan
└── journal.sqlite   Used to resume
```

## 6. Geometry

### Joining

Each resting object sinks slightly into its support so the join is solid:

$$
d_{\text{sink}} = 0.1\ \text{mm} \;<\; d_{\text{overlap limit}} = 0.3\ \text{mm}
$$

If a prompt has separate objects but no base, one is added and recorded as an assumption, because the scene must be one piece.

### Directions

Words such as "left" and "in front of" need one fixed meaning, given to every agent and used by the checks:

| Word | Meaning |
|---|---|
| Up | +Z, with the base resting at Z = 0 |
| Right / left | +X / -X, seen from the front |
| In front of / behind | Towards -Y / towards +Y |
| Left of a staircase | The left hand of a person walking up |
| "Other side of the sofa" (prompt 8) | The lamp's position mirrored across the sofa's centre, on the axis where they were apart |

Sizes the prompt does not give, such as the mug's, are chosen by the planner and listed in the report as assumptions.

### Checks

| Check | How it is measured |
|---|---|
| Closed mesh | Watertight, consistent face direction, positive volume; every object and the scene |
| One piece | Connected solids. A sealed cavity belongs to its outer solid; the raw surface count is also reported |
| Size | From the mesh: 0.5 mm, or 5% for organic shapes. Sizes of parts, such as one step, are measured on that part |
| Contact | Smallest gap before joining: at most 0.1 mm |
| Overlap | Deepest penetration for every pair: at most 0.3 mm |
| Through-holes | Hole count per object, plus rays along the hole |
| Printable | Fits 200 mm cube; walls at least 1.2 mm from sampled rays; organic shapes excluded |
| Round trip | Reload `scene.stl` from disk, repeat the first two checks |
| Counts and spacing | Extra: three mushrooms, four shelves, ten steps, none touching |
| Position | Extra: beside, in front of, left, on, enclosed, using the directions above |
| Prompt coverage | Extra: every item in the audit exists in the plan and the scene |

Hole count per closed object:

$$
\chi = V - E + F
$$

$$
g = 1 - \frac{\chi}{2}
$$

Facts that shaped these checks **[tested]**:

- A cube's hole disappears from the count once it sits on a base, so holes are measured **per object**.
- An arch open at the ground counts as zero holes alone, so "see through" needs a **ray test**.
- A sealed box has two separate surfaces, so a naive check reports two bodies.
- A correct 30 mm staircase measures 31.9 mm overall once a handrail is attached, so checking only the outer size would fail a good model. Measuring each step gave the right answer: ten steps, 5 mm high, 8 mm deep.

### Prompt 7: impossible request

Largest ball that fits a 40 mm box with minimum walls:

$$
D_{\max} = 40 - 2 \times 1.2 = 37.6\ \text{mm}
$$

The two possible repairs:

$$
\text{Shrink the ball: } \frac{50 - 37.6}{50} = 24.8\%
$$

$$
\text{Widen the box: } \frac{(50 + 2.4) - 40}{40} = 31.0\%
$$

The rule is the smallest relative change, so the ball shrinks to slightly under 37.6 mm. The report states the conflict, the change and the rejected option.

### Prompt 8: editing

The edit starts from the prompt 4 run. Unchanged objects are copied, never rebuilt, and SHA-256 hashes prove that the sofa and coffee table files are identical.

## 7. Security

| # | Threat | Protection | Proof |
|---|---|---|---|
| S1 | AI code steals the API key | Sandbox started with an empty environment | Fake key searched for everywhere, including `/proc` |
| S2 | AI code reads or changes our files | Only its job folder is writable; home folder absent | Read and write attacks fail |
| S3 | AI code uses the internet | No network inside the box | Connection and DNS attacks fail |
| S4 | Endless loop, memory or disk filling | Limits on time, CPU, memory, processes, file size | One attack per limit |
| S5 | Sandbox missing or broken | Probes run first; otherwise the program stops | Test with sandbox removed |
| S6 | Dangerous output file | Only a size-limited binary STL accepted; links and pickles refused | Malformed-file tests |
| S7 | Hidden instructions in a prompt | Prompt treated as data; agents have no shell or web access | Hostile prompts |
| S8 | File name escapes the run folder | Strict names and path checks | `../` and absolute paths |
| S9 | Key in Git or logs | Key from environment only; filter on logs; secret scan | Fake key never appears in `runs/` |
| S10 | Runaway spending | Worst-case cost checked before each call; limit on the key itself | Test at the limit |
| S11 | Closed model used by mistake | Exact allowlist; reply's model name checked | Disallowed model refused |
| S12 | Unsafe dependency | Hashed lock file, vulnerability scan, pinned CI actions | CI job |

**S1 is a real finding [tested].** A standard bubblewrap setup leaked a planted key through `/proc/1/environ`. Starting it with an empty environment fixed the leak.

**Choosing the sandbox:** the program uses the first one that passes all probes: bubblewrap, then Docker. This matters because Ubuntu 24.04 blocks bubblewrap by default through AppArmor, so many Linux laptops will need Docker or a small AppArmor profile. The README explains both, and CI sets one up explicitly. The program never tells users to switch the protection off system-wide.

**Remaining risk:** the sandbox shares the computer's kernel. A virtual machine would be stronger but too heavy for a laptop. The design note will say so.

## 8. Failures, resume and limits

- **Rate limit, timeout, server error:** retry with growing random waits.
- **Bad key or no credit:** stop with a clear message; resume later.
- **Malformed AI reply:** one repair request, then a failed step.
- **Killed process:** finished steps are kept, the interrupted one runs again. Files are written under a temporary name first, so none is half-written.
- **Interrupted model call:** its worst-case cost is recorded before sending, so a resumed run can never spend past its limit unnoticed.
- **Faulty object in storage:** a failed object is marked bad, so its hash can never be reused as a good copy. The `tear` fault tests this.
- **Default limits per run:** 40 steps, 300,000 tokens, USD 0.06, and three tries per object before changing model. At a limit, the best scene is returned with a list of what still fails.

### Injected faults

| Fault | Caught by | Fixed by |
|---|---|---|
| `float` | Contact check measures the 5 mm gap | Placing the mug again |
| `tear` | Closed-mesh check | Rebuilding that object only |
| `missing` | Prompt auditor's fresh list, compared by code; the critic's count is a second signal | Planner restores the mushroom; only it is built |
| `api` | Client sees two rate-limit errors | Waiting and retrying |

`missing` also removes the mushroom from the shared plan, so comparing the scene with the plan would wrongly pass. The auditor starts from the original prompt, so it still expects three.

## 9. Cost

Assumed: 6,000 input and 1,500 output tokens per call, with 18 cheap and 8 stronger calls per run.

$$
C_{\text{cheap}} = 18 \times \frac{6000 \times 0.02 + 1500 \times 0.15}{10^6} \approx 0.006
$$

$$
C_{\text{strong}} = 8 \times \frac{6000 \times 0.06 + 1500 \times 1.96}{10^6} \approx 0.026
$$

$$
C_{\text{comparison}} = 54 \times 0.0326 \approx 1.76\ \text{USD}
$$

The key from HR has a limit of **USD 6**, not the USD 8 in the email, and expires on 1 January 2027 **[tested]**. The cap per run is therefore USD 0.06. If every comparison run hit its cap:

$$
54 \times 0.06 = 3.24\ \text{USD}
$$

| Budget | USD |
|---|---|
| Comparison, at the cap | 3.24 |
| Eight prompts and four faults, at the cap | 0.72 |
| Development and practice prompts | 1.50 |
| Reserve | 0.54 |
| **Total** | **6.00** |

The key also requires providers that keep no data, so the client requests only those. Reviewers running their three prompts should use their own key.

Real numbers replace these after the first live run.

## 10. Today's work, in order

Each stage must pass its gate before the next one starts. Stages 1 to 5 need **no API key**.

| Stage | Build | Gate |
|---|---|---|
| 1. Foundation | Folders, settings, contracts, CI, secret scan | Empty program runs; module-border test passes |
| 2. Geometry and checks | Joining, placement, renderer, all checks | Every check gets known good and bad shapes right |
| 3. Sandbox | Both sandboxes, probes, attack tests | S1 to S6 pass |
| 4. Model client and storage | Retries, spending, allowlist, journal, resume | S8 to S11 pass; kill-and-resume passes |
| 5. Agents and orchestration | Seven agents, controller, single-agent version, faults | Full offline runs pass with scripted replies |
| **Key needed from here** | | |
| 6. First live runs | Prompts 1 and 2, model trial, real cost | Valid STL; cost within limits |
| 7. All prompts | Eight prompts, four faults, practice prompts | Outputs saved, including honest failures |
| 8. Freeze and compare | Code frozen, then 54 runs | Table produced by the script |
| 9. Documents | README, design note, licences, video script | Two-page limit met; fresh-clone install works |
| 10. Final check | `check_submission.py`, secret scan of full history | Nothing missing |

### Can this finish today?

Writing the code is the short part. At my writing speed, roughly 120,000 tokens of code, tests and documents takes:

$$
120 \times 7.25\ \text{s} = 870\ \text{s} \approx 15\ \text{min}
$$

The comparison is the long part. Assuming 20 seconds per model call and six runs at once:

$$
\frac{54 \times 26 \times 20\ \text{s}}{6} = 4680\ \text{s} = 78\ \text{min}
$$

Testing and fixing come on top, and I cannot predict that part. It is realistic today **only if an API key is available today**. Running six at once also affects the time results, so all three setups are mixed evenly and this is stated in the results. Every finished scene, in all three setups, is scored by the same checks.

### Making the comparison fair

| Setup | Supervisor | Specialist agents | Prompt auditor | Images |
|---|---|---|---|---|
| 1. Full system | Yes | Yes | Yes | Yes |
| 2. Vision off | Yes | Yes, without the critic | Yes | No |
| 3. Single model | No | No, `qwen/qwen3.8-27b` alone | No | Yes, through a render tool |

All use the same geometry tools, checks and limits. Setup 3 gets the stronger model so that it is a real competitor. Missing objects count as failed checks in every setup; the expected items for prompts 1 to 6 are written by hand and used **only for scoring**, never shown to an agent. The table shows the average and spread of three repeats.

## 11. What only you can do

| Needed | When | Why |
|---|---|---|
| ~~OpenRouter API key~~ | Done | Received from HR; stored only in the ignored `.env` file |
| Make the repository private | Before the first push | It is public, so other candidates could see it |
| Read the Qwen4 licence on Hugging Face | Before stage 9 | I cannot open that site from here |
| Record the video | After stage 8 | About five minutes; I provide the script |
| Read the code and design note | Before 30 December | The third interview will probably cover it |

**The key must never appear in** Git, traces, reports or the video. Before submission, scan the full history for it.

## 12. Nothing-missing checklist

| Assignment item | Where | Proof |
|---|---|---|
| R1 One command | `main.py` | Fresh-clone test |
| R2 Supervisor routes, with reasons | `supervisor.py`, `run_controller.py` | Trace shows different orders |
| R3 Vision finds, system corrects | `visual_critic.py`, `renderer.py` | Before and after images |
| Extra: nothing in the prompt is forgotten | `prompt_auditor.py`, `prompt_coverage.py` | `missing` fault trace |
| R4 Only failures rebuilt | `object_store.py` | Unchanged hashes |
| R5 Contradictions reported | `conflict_finder.py` | Prompt 7 report |
| R6 Sandbox | `sandbox/` | Attack tests |
| R7 Resume | `run_journal.py` | Kill tests |
| R8 Always ends within limits | `run_limits.py`, `best_scene.py` | Limit tests |
| R9 API failures, key safe | `model_client/` | `api` fault, secret scan |
| R10 Offline tests | `tests/` | CI with network blocked |
| Eight geometry checks | `checks/` | `checks.json` in each run |
| Saved files per run | `reporting/`, `storage/` | `check_submission.py` |
| At least two open-weight Qwen models | `allowed_models.py` | Trace |
| Open-source tools only | `LICENCES.md` | Generated, then checked by hand |
| Input images licensed | None are used | Stated in `LICENCES.md` |
| Ordinary laptop, no GPU | Whole design | Clean install; no GPU library |
| Eight prompts | `run_test_prompts.py` | `runs/prompt_*` |
| Positions: left, beside, in front | `directions.py`, `position.py` | Prompts 2, 3, 5 and 8 |
| Three unseen prompts | `practice_prompts.yaml` | Tried on prompts not used for tuning |
| Four injected faults | `fault_injection.py` | `runs/fault_*` |
| Comparison: 6 × 3 × 3 | `run_comparison.py` | Table with checks passed, revision rounds, cost, time |
| "Were the agents worth it?" | `COMPARISON.md` | Answer backed by numbers |
| README, design note, licences, video | `README.md`, `docs/`, `LICENCES.md` | `check_submission.py`, then you |

The design note must contain: the agent diagram, the data passed, model and tool choices, one dropped design, and what still fails.

## 13. Main risks

| Risk | Response |
|---|---|
| No API key today | Finish stages 1 to 5 and the document drafts; the rest starts when the key arrives |
| Repository grows too large | At most 200,000 triangles per scene, about 10 MB per STL. Comparison runs keep checks and traces, not every STL |
| Animals look crude | Pose guidance, critic feedback, honest reporting |
| Wall-thickness check gives false alarms | Calibrated on known shapes before it may reject anything |
| Auditor misreads a prompt | Code compares, two-round limit, disagreement reported; tested on all prompts |
| Model repeats the same mistake | Three tries, change model, keep the best version |
| Docker differs on a real Mac or Windows | Same probes everywhere. I can only test on Linux, so the README will say this |
