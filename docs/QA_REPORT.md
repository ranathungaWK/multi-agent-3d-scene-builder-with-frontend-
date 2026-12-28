# QA report

On 27 December 2026 the finished program was tested like a difficult user would test it: 143 live runs with the real
models (about $0.95), and 26 wrong keys, `.env` files and options on the command line. Every bug below was
fixed, and nearly all got an offline test (`tests/unit/test_hard_requests.py`, `test_request_reader.py`, `test_key_and_options.py`).

## Before and after

| Test | Before | After |
|---|---|---|
| 28 difficult or odd prompts | 9 ended well, and 2 of those were wrong | 26 of these and similar prompts: 24 ended well, the other 2 were fixed next |
| A question, a greeting or random letters | A pointless build of 1 to 3 minutes | An answer in about 5 seconds for less than $0.0001 |
| The 8 required prompts and 4 injected faults | All passed | All pass, recorded again in `runs/` |
| 6 new prompts that nothing was tuned for | Not tested | 5 passed at once, the sixth showed a bug that is now fixed |

## Bugs found and fixed

**What the user types**

| Bug | Now |
|---|---|
| `asdkjh qwoeiu` built an object and "every check passed" | A request reader decides first: scene, question or unclear |
| "What is the capital of France?" built an Eiffel tower | It gets an answer, and nothing is built |
| Spelling mistakes and other languages could never pass the audit | The request is put into correct English first. Numbers may not change |
| "Make the unicorn bigger" without a unicorn was a success | The user reads what the scene contains |
| "Move the cat to the other side" quietly became "beside" | The request stays. If there is no room, the table moves too, and the report says so |
| A prompt over 4000 characters was cut without a word | It is refused with the reason |

**Checks that were wrong**

| Bug | Now |
|---|---|
| Correct upright pipes were rejected, and one with a hole through its side passed | The view from above counts, and the bore is measured |
| A cube passed as a ball, and a cone as a pyramid | Balls, cubes and pyramids are checked for their shape |
| A sealed hollow inside a mug passed. Other programs count it as a second body | Hollows that nobody asked for are filled |
| Three cubes of 20, 30 and 40 mm could all become 40 mm | Every stated object size must be in the plan |
| "Three holes, one per direction" could become five | Holes are added up over all directions |
| Gaps between table legs counted as drilled holes, so a table with a hole for an umbrella failed | Only solid blocks need the exact number |
| A solid umbrella was "0.03 mm thin" at its sharp rim | Only parallel surfaces count as a wall |

**Scenes that could not be built**

| Bug | Now |
|---|---|
| "100 balls" gave 2 balls | Copies are written out by code, up to 40 objects, and the limit is reported |
| A 0.4 mm wall failed until the budget was used up | It is made 1.2 mm thick and reported as a contradiction |
| A glass and a bottle on a tray, an elephant on a ball, a large cube on a small one had "no free place" | All three work |
| "Add a flower beside the box" on a small base: the flower did not fit, so the planner deleted it | The planner always sees the edit, code names the size that fits, and a requested object may not be deleted |
| Animals and plants were lumps of about 10 blobs with a coarse surface, and a rabbit looked like a cat | Curved, mirrored and ring-shaped parts, six worked examples and a surface almost twice as fine |
| A surface that touches itself was not closed as STL, and a log could be built from blobs | Touching points move 0.03 mm apart. Anything with a hole or opening is built with CAD |
| Benches were planned on the picnic table and beside it at once | Beside wins |
| Pyramids, houses, cars and mug handles often failed or looked wrong | The modeller has a tested pattern for each |

**Keys, `.env` and options**

| Bug | Now |
|---|---|
| A `.env` from Windows Notepad (BOM, UTF-16), with `export` or a comment after the key did not work | All work |
| A damaged key was sent five times, for 30 seconds | Refused at once with advice |
| `--max-cost nan` switched the cost limit off. 0 and negative limits were accepted | Refused |
| No internet, no provider or an answer without text gave a technical message or a crash | Plain messages, and a retry where that helps |
| `--edit` with an unknown name left an empty folder behind | Refused, nothing is written |

## What can still go wrong

- **A detail in the wrong place can pass.** For "a 50 mm cube with a 20 mm sphere cut out of each corner", one run cut the
  corners and a later one cut the edges. Both passed. The report says when a size was not measured.
- **Complicated objects can still fail.** The hardest prompt here was a picnic table with
  benches and an umbrella: it failed several times, and only worked in all of its last runs after four of the fixes above.
- **The base is always rectangular.** A "round base" becomes a square one, and no check reports it.
- **Animals are simple**, and a snail or a turtle is not always easy to recognise.
- **The vision model** finds real mistakes, but also misses some. Its open remarks are in the report.
- Every run is different, so a prompt that passed here can fail next time. A failed run says what is wrong.
- Not tested: macOS, Windows and the Docker sandbox on real machines.
