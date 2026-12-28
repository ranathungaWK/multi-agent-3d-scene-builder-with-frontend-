| Setup | Runs | Checks passed | Fully correct runs | Runs with a visible major fault | Revision rounds | Cost per run | Time per run |
|---|---|---|---|---|---|---|---|
| Full system | 18 | 100.0% | 18 of 18 | 1 of 18 | 0.9 | $0.0044 | 32 s |
| No vision model | 18 | 100.0% | 18 of 18 | 2 of 18 | 0.8 | $0.0039 | 33 s |
| One model, no supervisor | 18 | 100.0% | 18 of 18 | 1 of 18 | 0.7 | $0.0098 | 31 s |

Fully correct runs per prompt (of three):

| Prompt | Full system | No vision model | One model, no supervisor |
|---|---|---|---|
| 1 | 3, $0.0012 | 3, $0.0007 | 3, $0.0100 |
| 2 | 3, $0.0044 | 3, $0.0050 | 3, $0.0080 |
| 3 | 3, $0.0019 | 3, $0.0011 | 3, $0.0053 |
| 4 | 3, $0.0109 | 3, $0.0088 | 3, $0.0098 |
| 5 | 3, $0.0048 | 3, $0.0046 | 3, $0.0111 |
| 6 | 3, $0.0032 | 3, $0.0030 | 3, $0.0145 |
