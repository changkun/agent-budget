# Machine-checked proofs

Lean 4 proofs of the propositions in `../modeling-and-simulation.pdf`, built on
[Mathlib](https://github.com/leanprover-community/mathlib4).

All proofs about maintenance use the model in `Model.lean`: the cost of an item is an arbitrary
function of the maintenance schedule. The example in `Linear.lean`, with cost rising in a straight
line, is one instance of it. Proposition 9 and section 5.2 have their own definitions.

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
| Section 2.3: three cases without synergy | `noSynergy_full`, `noSynergy_lasting`, `noSynergy_kinds` and `noSynergy_prod` | `Model.lean` |
| Section 2.3: assumption 2, maintenance affects later items only | `Causal` (a definition) | |
| Section 2.3: two cases with synergy | `synergy_example`, `synergy_example_partial` | |
| Proposition 1 | `delivers_ge`, `delivers_le`, `delivers_more` | |
| Proposition 2 | `one_task_iff_from` (from `one_task_iff` and assumption 2) | |
| Proposition 3 | `extra_repair` | |
| Proposition 4 | `saving_le_sum`, `some_schedule_pays_iff` | |
| Proposition 5 (a) | `never_pays_of_rate_le` | `Bounds.lean` |
| Proposition 5 (a), incomplete repairs | `never_pays_partial` | |
| Proposition 5 (a), tasks decided on the way | `never_pays_adaptive` | |
| Proposition 5 (a), more inherited debt than items to do | `never_pays_of_rate_le_inherited` | |
| Proposition 5 (b) | `never_pays_of_total_le` | |
| Proposition 6 | `half_test`, `some_schedule_pays_iff_half` | |
| Proposition 7 | `saving_split`, `useless_kind` | `Model.lean` |
| Proposition 8 (a), and larger drops or cheaper tasks | `rule_saving`, `lasting_saving_ge` | `Threshold.lean` |
| Proposition 8 (b) | `rule_pays_iff` | |
| Proposition 8 (c) | `stays_ahead`, `behind_before`, `NB_loose`, `NB_bounds` | |
| Proposition 9 (a) | `false_trigger` (limit for many independent sessions, by the central limit theorem) | `FalseTrigger.lean` |
| Proposition 9 (b) | `always_fires` | `Threshold.lean` |
| Proposition 10 (a), (b) | `lin_gain`, `lin_never_pays`, `lin_pays_iff` | `Linear.lean` |
| Proposition 10 (c) | `plain_eq`, `delivered_near_sqrt`, `delivered_asymptotic`, `delivered_double` | |
| Proposition 10 (d); a repair recovers about half | `excess_lt_two_tasks`, `recovered_le` | |
| Proposition 10 (e) | `periodic_cost`, `average_min` | |
| Proposition 10 (f) | `lin_everyL`, `Ntheta_full`, `payback_min` | |
| Section 5.2, both equations | `perDelivered_eq`, `hasDerivAt_log_perDelivered` | `Failure.lean` |

## What is not proved

- Proposition 11, the usable weekly budget. It needs the renewal theorem, which Mathlib does not have.
- The phase-averaged break-even point. It is an approximation in the paper; only the exact range
  around it is proved.
- Anything about real codebases. The proofs show what follows from the assumptions, not that the
  assumptions hold.
