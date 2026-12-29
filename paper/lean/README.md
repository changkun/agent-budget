# Machine-checked proofs

Lean 4 proofs of the propositions in `../modeling-and-simulation.pdf`, built on
[Mathlib](https://github.com/leanprover-community/mathlib4).

- Propositions 2 to 5 and 7 and Corollary 1 start from `Model.lean`, which defines the cost of a list
  of steps (deliver an item, or do a maintenance task). The paper's formulas are proved from that
  definition, not assumed.
- Propositions 9 to 13 start from `Weak.lean`, where the cost of an item is an arbitrary function of
  the schedule. `linear_case` shows that the first model with full repairs meets its conditions.
- Proposition 6 and section 3.7 have their own definitions.

## Check them

Install [elan](https://github.com/leanprover/elan), then:

```
cd paper/lean
lake exe cache get    # downloads a compiled Mathlib
lake build            # fails if any proof fails
```

If the cache host is blocked, `lake build` compiles the needed part of Mathlib from source. That
takes tens of minutes on 4 cores.

Lake prints warnings that these files do not use Lean's module system. They do not matter here.

`AgentBudget/Audit.lean` stops the build if a theorem listed below uses `sorry` or any axiom other
than Lean's three standard ones (`propext`, `Classical.choice`, `Quot.sound`).

## What is proved

| Paper | Theorem | File |
|---|---|---|
| Proposition 1 | `delivers_ge`, `delivers_le` | `Maintenance.lean` |
| Proposition 2, equation 1 | `once_saving`, `once_pays_iff` | |
| Extra repair between two others | `extra_repair_saving` | |
| `N* = 2 √(μ/β)`, for a repair at any real-valued point | `exists_timing_iff` | |
| Proposition 3 | `saving_le_runs`, `saving_le` | |
| Corollary 1 | `never_pays`, `never_delivers_more`; the bound is sharp: `pays_above` | |
| `β = 0`: every task loses `μ` | `zero_debt` | |
| Proposition 4 (a) | `plain_eq`, `delivered_near_sqrt`, `delivered_asymptotic`, `delivered_double` | `Growth.lean` |
| Proposition 4 (b) and the best interval | `periodic_cost`, `average_min` | |
| Proposition 4 (c); a repair recovers about half | `excess_lt_two_tasks`, `recovered_le` | |
| Proposition 5 (a) | `rule_saving`, `rule_pays_iff`, `Ntheta_full` | `Threshold.lean` |
| Proposition 5 (b) | `stays_ahead`, `behind_before`, `NB_loose`, `NB_bounds` | |
| Best interval for the break-even point | `payback_min` | |
| Proposition 6 (a) | `false_trigger` (limit for many independent sessions, by the central limit theorem) | `FalseTrigger.lean` |
| Proposition 6 (b) | `always_fires` | `Threshold.lean` |
| Proposition 7 | `saving_split`, `unrepairable` | `Channels.lean` |
| Section 3.7, both equations | `perDelivered_eq`, `hasDerivAt_log_perDelivered` | `Failure.lean` |
| Proposition 9 (no assumptions) | `one_task_iff` | `Weak.lean` |
| Proposition 10 | `saving_le_sum`, `some_schedule_pays_iff` | |
| The three cases without synergy | `noSynergy_full`, `noSynergy_lasting`, `noSynergy_kinds` and `noSynergy_prod` | |
| A case with synergy | `synergy_example` | |
| Proposition 11 | `never_pays_of_rate_le`, `never_pays_partial`, `pays_of_rate_ge` | |
| The same for tasks decided on the way | `never_pays_adaptive` | |
| Proposition 12 | `half_test`, `some_schedule_pays_iff_half` | |
| Proposition 13 | `rule_saving_any_growth`, `lasting_saving_ge` | |

## What is not proved

- Proposition 8, the usable weekly budget. It needs the renewal theorem, which Mathlib does not have.
- The phase-averaged break-even point. It is an approximation in the paper; only the exact range
  around it is proved.
- Anything about real codebases. The proofs show what follows from the assumptions, not that the
  assumptions hold.
