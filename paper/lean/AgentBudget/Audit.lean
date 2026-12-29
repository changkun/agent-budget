import AgentBudget.Linear
import AgentBudget.Failure
import AgentBudget.FalseTrigger

/-!
# Axiom audit

Stops the build if a theorem of the paper rests on `sorry` or on a nonstandard axiom.
-/

open Lean Elab Command

elab "#audit " names:ident* : command => do
  for n in names do
    let name ← liftCoreM <| realizeGlobalConstNoOverloadWithInfo n
    for a in ← liftCoreM <| collectAxioms name do
      unless [``propext, ``Classical.choice, ``Quot.sound].contains a do
        throwErrorAt n "{name} depends on {a}"

open AgentBudget in
#audit delivers_ge delivers_le delivers_more
  one_task_iff one_task_iff_from extra_repair saving_le_sum some_schedule_pays_iff
  noSynergy_full noSynergy_lasting noSynergy_prod noSynergy_kinds synergy_example
  synergy_example_partial
  saving_split useless_kind
  never_pays_of_rate_le never_pays_of_rate_le_inherited never_pays_of_total_le never_pays_partial never_pays_adaptive pays_of_rate_ge
  half_test some_schedule_pays_iff_half
  fires_iff lasting_saving lasting_saving_ge rule_saving rule_pays_iff
  stays_ahead behind_before NB_loose NB_bounds always_fires false_trigger
  lin_gain lin_never_pays lin_pays_iff exists_timing_iff plain_eq
  delivered_near_sqrt delivered_asymptotic delivered_double periodic_cost average_min
  excess_lt_two_tasks recovered_le lin_everyL Ntheta_full payback_min
  perDelivered_eq hasDerivAt_log_perDelivered
