# Were the extra agents worth it?

**For quality, no. For cost, yes.** One Qwen model with all the tools passed as many checks as the whole team and was as
fast. The team did the same work for a bit less than half the money.

## What was compared

Prompts 1 to 6, three times each, in three setups: 54 runs, all on the same final code. All setups use the same tools,
checks and limits. The single model is the stronger of our two main models, `qwen/qwen3.8-27b`.

| Setup | Runs | Checks passed | Runs that pass every check | Looks right (review of the images) | Revision rounds | Cost per run | Time per run |
|---|---|---|---|---|---|---|---|
| Full system | 18 | 100.0% | 18 of 18 | 18 of 18 | 0.9 | $0.0044 | 32 s |
| No vision model | 18 | 100.0% | 18 of 18 | 16 of 18 | 0.8 | $0.0039 | 33 s |
| One model, no supervisor | 18 | 100.0% | 18 of 18 | 17 of 18 | 0.7 | $0.0098 | 31 s |

Average cost per prompt (all runs passed every check):

| Prompt | Full system | No vision model | One model |
|---|---|---|---|
| 1 cube | $0.0012 | $0.0007 | $0.0100 |
| 2 table, mug, cat | $0.0044 | $0.0050 | $0.0080 |
| 3 staircase | $0.0019 | $0.0011 | $0.0053 |
| 4 living room | $0.0109 | $0.0088 | $0.0098 |
| 5 rabbit, log | $0.0048 | $0.0046 | $0.0111 |
| 6 gatehouse | $0.0032 | $0.0030 | $0.0145 |

## Why the team is cheaper

- **Each specialist reads only its own instructions.** The single model needs all of them in every call: its first call
  has about 8,000 input tokens, and a run uses 68,000 on average. A run of the full system uses 20,000.
- **Short decisions go to the cheaper model.** Planning and routing use Qwen4 35B-A3B.
- **Two single-model runs were unusually expensive** (cube 1 and gatehouse 3): twice each, the reply hit its limit of
  5,000 tokens. Without these two runs the single model costs $0.0078 per run, still clearly more than the team.

## 100% does not mean the models look right

The checks measure solids, sizes, contact and holes. We also looked at the images of all 54 scenes, with the help of an
AI assistant and knowing which setup made which scene. Three scenes pass every check but are wrong:

- `prompt3_no_vision_3`: a second, loose handrail sticks out into the air.
- `prompt5_no_vision_2`: the rabbit looks like a cat.
- `prompt5_single_2`: the log is drilled through its side, not along its length.

The AI judge that scores every scene found only the first one, and marked three scenes that looked acceptable to us. All
nine gatehouses have two round towers, an open arch and battlements:

![The nine gatehouses](images/gatehouses.png)

## What each part added

- **Supervisor and specialists:** lower cost, not better results.
- **Vision:** about 13% more cost. The critic reported no fault in these 18 runs, so it changed nothing here. That the full
  system has no wrong scene is therefore chance, not proof that vision helps. In other runs it did lead to a correction,
  such as the [missing mug handle](images/critic_correction.png).
- **The checks by code** help every setup equally. They are the main reason why a single model does so well.

## An earlier round gave a different answer

We ran the same 54 runs before the [QA round](QA_REPORT.md) and the better animals:

| Setup | Cost before | Cost now | Time before | Time now |
|---|---|---|---|---|
| Full system | $0.0074 | $0.0044 | 56 s | 32 s |
| No vision model | $0.0047 | $0.0039 | 37 s | 33 s |
| One model | $0.0073 | $0.0098 | 29 s | 31 s |

Every run passed then too, and our answer was "not worth it". Since then the instructions gained worked examples, which
more than doubled what the single model reads in each call. The team also needs fewer corrections. The saving
therefore depends on how long the instructions are: a single model with shorter ones would close part of the gap. The old
data is in the Git history.

## How far to trust this

- Three repeats per prompt are few. A difference of one or two scenes, or of a few seconds, can be chance.
- Times were measured with four runs at once now and six before, so part of the faster times comes from that.
- The six prompts were used during development. They are small: one to five objects.
- Not every prompt is cheaper with the team: the living room cost about the same in all setups.

**What we would ship:** the team without the vision model in the loop, and the vision model as a final reviewer that
reports faults to a person. If simple code matters more than half a cent per scene, one model with these checks is just as
good.

Repeat it with `uv run python scripts/run_comparison.py` after deleting `comparison/runs`, because finished runs are kept.
Raw data: [comparison/](../comparison/).
