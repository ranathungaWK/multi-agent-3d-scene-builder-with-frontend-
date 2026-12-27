# Were the extra agents worth it?

**Not on these six prompts.** One Qwen model with all the tools did as well as the whole team, and was faster.

## What was compared

Prompts 1 to 6, three times each, in three setups: 54 runs. All setups use the same tools, checks and limits. The single
model is the stronger of our two main models, `qwen/qwen3.8-27b`.

| Setup | Runs | Checks passed | Runs that pass every check | Visible major fault (AI judge) | Revision rounds | Cost per run | Time per run |
|---|---|---|---|---|---|---|---|
| Full system | 18 | 100.0% | 18 of 18 | 2 of 18 | 1.9 | $0.0074 | 56 s |
| No vision model | 18 | 100.0% | 18 of 18 | 2 of 18 | 1.2 | $0.0047 | 37 s |
| One model, no supervisor | 18 | 100.0% | 18 of 18 | 1 of 18 | 1.0 | $0.0073 | 29 s |

Average cost per prompt (all runs passed every check):

| Prompt | Full system | No vision model | One model |
|---|---|---|---|
| 1 cube | $0.0010 | $0.0006 | $0.0028 |
| 2 table, mug, cat | $0.0106 | $0.0107 | $0.0095 |
| 3 staircase | $0.0013 | $0.0009 | $0.0030 |
| 4 living room | $0.0056 | $0.0054 | $0.0095 |
| 5 rabbit, log | $0.0055 | $0.0037 | $0.0085 |
| 6 gatehouse | $0.0201 | $0.0068 | $0.0104 |

These runs were made before the [QA round](QA_REPORT.md) and were not repeated. Its stricter checks would change one of them:
the mug of `prompt2_single_2` has a sealed hollow, so the single model would have 17 of 18. The conclusion stays the same.

## 100% does not mean the models look right

The checks measure solids, sizes, contact and holes. They do not know what a battlement is. All nine gatehouses pass,
but looking at the images only **5 of 9** match the prompt:

![The nine gatehouses](images/gatehouses.png)

- `full_1`: no battlements and a flat opening. `full_3`: the towers are cut off and no longer round.
- `no_vision_1`: the towers lie on their sides. `single_1`: a flat opening in place of an arch.

So the full system got 1 of 3 right here, and the other two setups 2 of 3 each. The AI judge noticed only two of these
four faults. Only the gatehouses were reviewed this way; the other 45 runs were not reviewed one by one.

## What each part added

- **Supervisor and specialists:** no better results. The gain is cost on simple prompts, because the cheaper model does
  the planning and routing: prompts 1 and 3 cost about a third to a half of the single model.
- **Vision:** it raised the cost by about 57% and the time by about half. It did lead to real corrections, such as the
  [missing mug handle](images/critic_correction.png), although the new one is only a stub. It also failed on `full_1`: the critic named the missing
  battlements twice, the modeller did not add them, and the third look passed the scene.
- **The checks by code** help every setup equally. They are the main reason why a single model does so well.

## How far to trust this

- Times were measured with six runs at once, so a run on its own can be faster.
- Three repeats per prompt are few. An earlier round, before the last improvements, gave the single model 15 of 18:
  it failed all three gatehouses. Better error messages and the same retry settings as the team closed that gap. A
  difference of a few runs can therefore come from the instructions, or from chance.
- The six prompts were used during development. On five new prompts, written after the code was frozen, the full system
  passed every check on four. It could not build a playground slide, and said so.
- The code for "the other side of", the sandbox start and one error message changed while the 54 runs were going. None
  of the six prompts uses the first, and the other two do not change what the models are asked.

**What we would ship:** one model with these tools and checks, plus the vision model as a final reviewer that reports
faults to a person. The team would have to prove itself on larger scenes first.

Repeat it with `uv run python scripts/run_comparison.py`. Raw data: [comparison/](../comparison/).
