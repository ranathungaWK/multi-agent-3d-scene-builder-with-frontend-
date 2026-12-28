# Were the extra agents worth it?

**Yes for cost, no for quality.** All three setups passed every check, but the team cost less than half as much as one
model.

## What we did

- Ran prompts 1 to 6, three times each, in three setups: 54 runs.
- Used the same code, tools, checks and limits for all of them.
- Used `qwen/qwen3.8-27b` as the single model.

## Results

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
