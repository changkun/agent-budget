# Fork experiment on SlopCodeBench

Plan (Chinese): [PLAN-redo.md](../../PLAN-redo.md). One chain of requirements is implemented step
by step by one model; after an early step the code forks, one branch is refactored once, and
both branches implement the remaining steps.

| File | Role |
|---|---|
| `config.toml` | problems and fork points, models, prices, limits; fixed before paid runs |
| `prompts/` | the four prompts, identical for all models |
| `task.py`, `grade_plugin.py` | spec text without benchmark markers; sandboxed grading |
| `design.py` | the fork as a list of jobs |
| `run.py` | `plan`, `check`, `run`, `restore`, `status` |
| `analyze.py` | the estimates fixed in the plan |
| `check_*.py` | stage 0: checks without model calls, results in `data/` |
| `setup.sh`, `requirements.lock` | prepare a fresh machine |

```sh
experiments/slopcode/setup.sh
python3 experiments/slopcode/run.py check     # sandbox, network limits, API key; free
python3 experiments/slopcode/run.py plan 1    # jobs and estimated cost of a stage; free
python3 experiments/slopcode/run.py run 1     # paid
python3 -m unittest tests.test_agentbudget tests.test_slopcode
```

On a new machine: `setup.sh`, clone the data repository, set `mirror_dir`, then
`run.py restore` before the next `run`. `run` refuses to start if the mirror knows more than the
local work directory, or if another run is active.

`run` also refuses to start until `check` passes and `mirror_dir` names a clone of a private data
repository. Transcripts and code states go there, not into this public repository, because they
contain benchmark text that must stay out of training data.
