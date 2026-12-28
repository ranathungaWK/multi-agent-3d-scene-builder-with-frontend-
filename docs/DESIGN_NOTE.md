# Design note: multi-agent 3D scene builder

**Idea:** models propose, plain code measures. No model can approve its own geometry.

![Agents and the data between them](images/agents.svg)

After every step the supervisor receives a summary (what is built, what failed, what is possible) and returns the next
agent with a reason. The order is not fixed. Code only refuses impossible choices, such as finishing while a check fails.

## Agents and data

| Agent | Receives | Returns | Model |
|---|---|---|---|
| Request reader | Prompt, once at the start | Scene, question or unclear; correct English | Qwen4 35B-A3B |
| Supervisor | Summary of the state | Next agent, target, reason | Qwen4 35B-A3B |
| Planner | Prompt | Objects, sizes, relations, conflicts | Qwen4 35B-A3B |
| CAD modeller | One object, last error, own images after criticism | build123d code, run in the sandbox | Qwen3.8 27B |
| Organic modeller | One object, as above | List of simple shapes, blended by code | Qwen3.8 27B |
| Assembler | Measured sizes, relations | Position hints; code computes the exact positions | Qwen4 35B-A3B |
| Visual critic | Prompt and images, not the plan | Faults, each with an action | Qwen3.8 27B |
| Prompt auditor | Only the original prompt | What must exist; code compares this with the scene | Qwen4 35B-A3B |

All messages are typed and validated (pydantic). Each step is saved in SQLite, so a killed run continues at the next step.

## Main choices

- **Modular monolith:** one command and easy offline tests. Only AI-written code runs in its own process, in a sandbox
  without network, files or secrets, which is attacked with test code before every run.
- **Two main models:** the small mixture-of-experts model is cheap for many short decisions. The 27B model writes better
  code and can see. Qwen3.6 35B-A3B is the backup. An allow-list blocks models without open weights.
- **build123d** gives exact solids, **manifold3d** joins them into one closed body, **embreex** draws images without a GPU.
- **Conflicts are solved by code:** it compares the possible changes and takes the smallest one. For prompt 7 the ball
  shrinks by 25.2%, because the box would have to grow by 31.5%.

## One design we dropped

**Image-to-3D for animals (TripoSR).** It looks more realistic, but needs a GPU and returns meshes that are often not
closed and have no reliable size. Animals are now blended from simple shapes: always closed and exact in size, but
stylised.

## Results

All eight prompts and all four injected faults pass every check. In 54 comparison runs **the extra agents did not improve
quality, but cut the cost by more than half**: one model with the same tools also passed 18 of 18 runs in the same time,
at $0.0098 a run against $0.0044 ([details](COMPARISON.md)). The checks did more for quality than the number of agents.

## What still fails

- **Parts that are not measured can be missing.** In the comparison, 3 of 54 scenes pass but look wrong.
- **The critic is not reliable.** It misses faults, reports some that do not exist, and gives in after two rounds. Its
  open remarks are listed in the report.
- **Details can be in the wrong place:** a cube with cut corners once came out with cut edges, and passed.
- **Animals are simple:** one rabbit in the comparison looks like a cat.
- **Help in the instructions:** they contain patterns for stairs, arches, houses, cars and mugs. Other shapes depend on the
  model alone. A [round of 143 test runs](QA_REPORT.md) found and fixed more than 20 bugs.
- **Next step:** turn named parts ("battlements", "railing") into measurable checks, so that code can prove them.
