import AgentBudget.Growth
import AgentBudget.Channels
import AgentBudget.Failure
import AgentBudget.FalseTrigger
import AgentBudget.Weak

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
#audit delivers_ge delivers_le once_saving once_pays_iff extra_repair_saving exists_timing_iff
  saving_le_runs saving_le never_pays never_delivers_more pays_above zero_debt
  plain_eq delivered_near_sqrt delivered_asymptotic delivered_double periodic_cost average_min
  excess_lt_two_tasks recovered_le
  rule_saving rule_pays_iff Ntheta_full stays_ahead behind_before NB_loose NB_bounds payback_min
  false_trigger always_fires saving_split unrepairable
  perDelivered_eq hasDerivAt_log_perDelivered
  one_task_iff saving_le_sum some_schedule_pays_iff noSynergy_full noSynergy_lasting noSynergy_prod
  noSynergy_kinds
  synergy_example never_pays_of_rate_le never_pays_partial
  never_pays_adaptive pays_of_rate_ge linear_case half_test
  some_schedule_pays_iff_half rule_saving_any_growth lasting_saving_ge
