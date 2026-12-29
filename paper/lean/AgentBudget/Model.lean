import Mathlib.Algebra.BigOperators.Intervals
import Mathlib.Algebra.Order.BigOperators.Ring.Finset
import Mathlib.Basic.Real.Basic
import Mathlib.Data.Finset.Max
import Mathlib.Tactic.FieldSimp
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Positivity.Basic
import Mathlib.Tactic.Ring

/-!
# The model, and when maintenance pays (sections 2 and 3.1 to 3.3)

A schedule `T` is a set of maintenance tasks. `c T j` is the expected cost of item `j` under
schedule `T`, and `m k` the cost of task `k`. `c` is an arbitrary function: items may differ in
size, cost may grow in any shape or fall, and maintenance may help some items and hurt others.

Items are numbered from 0. Where a task is a number `k`, it is done after `k` items, just before
item `k`.
-/

namespace AgentBudget

open Finset

/-! ## Comparing deliveries by comparing costs -/

/-- `N` is the number of items that cost function `C` delivers under budget `S`. -/
def Delivers (C : ℕ → ℝ) (S : ℝ) (N : ℕ) : Prop := IsGreatest {n | C n ≤ S} N

theorem delivers_ge {C₀ C : ℕ → ℝ} {S : ℝ} {N₀ N : ℕ} (h₀ : Delivers C₀ S N₀)
    (h : Delivers C S N) (hc : C N₀ ≤ C₀ N₀) : N₀ ≤ N :=
  h.2 (hc.trans h₀.1)

theorem delivers_le {C₀ C : ℕ → ℝ} {S : ℝ} {N₀ N : ℕ} (h₀ : Delivers C₀ S N₀)
    (h : Delivers C S N) (hc : C₀ N ≤ C N) : N ≤ N₀ :=
  h₀.2 (hc.trans h.1)

/-- The saving yields a further item once it pays for that item. -/
theorem delivers_more {C₀ C : ℕ → ℝ} {S : ℝ} {N₀ N : ℕ} (h₀ : Delivers C₀ S N₀)
    (h : Delivers C S N) (hc : C (N₀ + 1) ≤ C₀ N₀) : N₀ < N :=
  h.2 (hc.trans h₀.1)

section
variable {κ : Type*} {c : Finset κ → ℕ → ℝ} {m : κ → ℝ} {N : ℕ}

/-- Expected cost of `N` items under the schedule `T`. -/
def total (c : Finset κ → ℕ → ℝ) (m : κ → ℝ) (N : ℕ) (T : Finset κ) : ℝ :=
  ∑ j ∈ range N, c T j + ∑ k ∈ T, m k

/-- What the schedule `T` saves on the items, before paying for the maintenance. -/
def gain (c : Finset κ → ℕ → ℝ) (N : ℕ) (T : Finset κ) : ℝ := ∑ j ∈ range N, (c ∅ j - c T j)

/-- Several tasks together save no more than the sum of what each would save alone. -/
def NoSynergy (c : Finset κ → ℕ → ℝ) (N : ℕ) : Prop := ∀ T, gain c N T ≤ ∑ k ∈ T, gain c N {k}

/-- The same for a single number, such as the cost of one item. -/
def NoSynergyAt (a : Finset κ → ℝ) : Prop := ∀ T, a ∅ - a T ≤ ∑ k ∈ T, (a ∅ - a {k})

theorem total_saving (T : Finset κ) :
    total c m N ∅ - total c m N T = gain c N T - ∑ k ∈ T, m k := by
  simp only [total, gain, sum_sub_distrib, sum_empty]; ring

/-! ## One task -/

/-- One task pays if and only if the sum of its savings on the items exceeds its cost. -/
theorem one_task_iff (k : κ) : total c m N {k} < total c m N ∅ ↔ m k < gain c N {k} := by
  rw [← sub_pos, total_saving, sum_singleton, sub_pos]

/-! ## Several tasks -/

theorem saving_le_sum (h : NoSynergy c N) (T : Finset κ) :
    total c m N ∅ - total c m N T ≤ ∑ k ∈ T, (gain c N {k} - m k) := by
  rw [total_saving, sum_sub_distrib]; exact sub_le_sub_right (h T) _

/-- Some schedule pays if and only if some single task pays. -/
theorem some_schedule_pays_iff (h : NoSynergy c N) :
    (∃ T, total c m N T < total c m N ∅) ↔ ∃ k, m k < gain c N {k} := by
  constructor
  · rintro ⟨T, hT⟩
    by_contra hno
    push Not at hno
    have := (saving_le_sum (m := m) h T).trans (sum_nonpos fun k _ => sub_nonpos.2 (hno k))
    linarith
  · rintro ⟨k, hk⟩
    exact ⟨{k}, (one_task_iff k).2 hk⟩

/-- It is enough to check the assumption item by item. -/
theorem noSynergy_of_items (h : ∀ j < N, NoSynergyAt fun T => c T j) : NoSynergy c N := by
  intro T
  simp only [gain]
  rw [sum_comm]
  exact sum_le_sum fun j hj => h j (mem_range.1 hj) T

end

variable {c : Finset ℕ → ℕ → ℝ} {m : ℕ → ℝ} {N : ℕ}

/-! ## Maintenance acts forwards only -/

/-- The cost of item `j` depends only on the tasks done before it. -/
def Causal (c : Finset ℕ → ℕ → ℝ) : Prop := ∀ T j, c T j = c (T.filter (· ≤ j)) j

/-- Then the saving of a task before item `k` comes from the items `k, …, N - 1` only. -/
theorem gain_from (h : Causal c) (k : ℕ) : gain c N {k} = ∑ j ∈ Ico k N, (c ∅ j - c {k} j) := by
  have h0 : ∀ j < k, c ∅ j - c {k} j = 0 := fun j hj => by
    rw [h {k} j, filter_singleton, ite_eq_right (by omega), sub_self]
  symm
  refine sum_subset (fun j hj => mem_range.2 (mem_Ico.1 hj).2) fun j hj hj' => h0 j ?_
  by_contra hc
  exact hj' (mem_Ico.2 ⟨not_lt.1 hc, mem_range.1 hj⟩)

/-- One task before item `k` pays if and only if it saves more than it costs on the items after
it. -/
theorem one_task_iff_from (h : Causal c) (k : ℕ) :
    total c m N {k} < total c m N ∅ ↔ m k < ∑ j ∈ Ico k N, (c ∅ j - c {k} j) := by
  rw [one_task_iff, gain_from h]

/-! ## Two kinds of maintenance without synergy -/

/-- The most recent task at or before item `j`; `⊥` if there is none. -/
def last (T : Finset ℕ) (j : ℕ) : WithBot ℕ := (T.filter (· ≤ j)).max

theorem unbotD_natCast (k : ℕ) : (k : WithBot ℕ).unbotD 0 = k := rfl

theorem last_empty (j : ℕ) : last ∅ j = ⊥ := by simp [last]

theorem last_singleton (k j : ℕ) : last {k} j = if k ≤ j then (k : WithBot ℕ) else ⊥ := by
  by_cases h : k ≤ j <;> simp [last, filter_singleton, h]

theorem last_cases (T : Finset ℕ) (j : ℕ) :
    last T j = ⊥ ∨ ∃ k ∈ T, k ≤ j ∧ last T j = k := by
  rcases (T.filter (· ≤ j)).eq_empty_or_nonempty with h | h
  · left; simp [last, h]
  · right
    obtain ⟨k, hk⟩ := max_of_nonempty h
    have := mem_filter.1 (mem_of_max hk)
    exact ⟨k, this.1, this.2, hk⟩

/-- Full repairs of one kind of debt: the cost of an item depends on the most recent task only, in
any way, as long as a repaired codebase is no worse than one that was never maintained. The
project may start with inherited debt. -/
theorem noSynergyAt_full {C : WithBot ℕ → ℝ} {j : ℕ} (hC : ∀ k ≤ j, C k ≤ C ⊥) :
    NoSynergyAt fun T => C (last T j) := by
  intro T
  have hnn : ∀ k ∈ T, 0 ≤ C (last ∅ j) - C (last {k} j) := fun k _ => by
    rw [last_empty, last_singleton, sub_nonneg]
    split_ifs with h
    · exact hC k h
    · exact le_rfl
  rcases last_cases T j with h | ⟨k, hk, hkj, h⟩
  · simp only [h, last_empty, sub_self] at hnn ⊢
    exact sum_nonneg hnn
  · have h1 := single_le_sum hnn hk
    have h2 : last {k} j = k := by rw [last_singleton, ite_eq_left hkj]
    simpa only [h, h2] using h1

theorem noSynergy_full {C : WithBot ℕ → ℕ → ℝ} (hC : ∀ j < N, ∀ k ≤ j, C k j ≤ C ⊥ j) :
    NoSynergy (fun T j => C (last T j) j) N :=
  noSynergy_of_items fun j hj => noSynergyAt_full (C := fun a => C a j) (hC j hj)

/-- Partial repairs that take off a lasting amount `δ k`, unaffected by the other tasks, whatever
the cost without them. -/
theorem noSynergy_lasting (u δ : ℕ → ℝ) :
    NoSynergy (fun T j => u j - ∑ k ∈ T.filter (· ≤ j), δ k) N := by
  refine noSynergy_of_items fun j _ T => ?_
  simp only [filter_empty, sum_empty, sub_zero, sub_sub_cancel]
  rw [sum_filter]
  refine sum_le_sum fun k _ => ?_
  rw [filter_singleton]; split_ifs <;> simp

section
variable {C : WithBot ℕ → ℕ → ℝ}

theorem gain_full (k : ℕ) (hk : k ≤ N) :
    gain (fun T j => C (last T j) j) N {k} = ∑ j ∈ Ico k N, (C ⊥ j - C k j) := by
  rw [gain, ← sum_range_add_sum_Ico _ hk, sum_eq_zero, zero_add]
  · refine sum_congr rfl fun j hj => ?_
    rw [last_empty, last_singleton, ite_eq_left (mem_Ico.1 hj).1]
  · intro j hj
    rw [last_empty, last_singleton, ite_eq_right (by simpa using hj), sub_self]

theorem gain_full_late (k : ℕ) (hk : N ≤ k) :
    gain (fun T j => C (last T j) j) N {k} = 0 := by
  refine sum_eq_zero fun j hj => ?_
  have := mem_range.1 hj
  beta_reduce
  rw [last_empty, last_singleton, ite_eq_right (by omega), sub_self]

end

/-! ## One more repair between two others -/

theorem last_eq {T : Finset ℕ} {j k : ℕ} (hk : k ∈ T) (hkj : k ≤ j) (h : ∀ t ∈ T, t ≤ j → t ≤ k) :
    last T j = k := by
  refine le_antisymm (Finset.max_le fun t ht => ?_) (Finset.le_max (mem_filter.2 ⟨hk, hkj⟩))
  exact WithBot.coe_le_coe.2 (h t (mem_filter.1 ht).1 (mem_filter.1 ht).2)

theorem last_insert_of_lt {T : Finset ℕ} {j k : ℕ} (h : j < k) : last (insert k T) j = last T j := by
  rw [last, filter_insert, ite_eq_right (by omega), last]

/-- With full repairs, a repair at `k` that is followed by the next one at `b` changes only the
items in between, whatever the rest of the schedule is. -/
theorem extra_repair {C : WithBot ℕ → ℕ → ℝ} {T : Finset ℕ} {k b : ℕ} (hk : k ∉ T) (hb : b ∈ T)
    (hkb : k < b) (hbN : b ≤ N) (hgap : ∀ t ∈ T, t < k ∨ b ≤ t) :
    total (fun T j => C (last T j) j) m N T - total (fun T j => C (last T j) j) m N (insert k T)
      = ∑ j ∈ Ico k b, (C (last T j) j - C k j) - m k := by
  have hlate : ∀ j, b ≤ j → last (insert k T) j = last T j := by
    intro j hj
    rcases last_cases T j with h | ⟨t, ht, htj, h⟩
    · have : (b : WithBot ℕ) ≤ last T j := Finset.le_max (mem_filter.2 ⟨hb, hj⟩)
      rw [h] at this; exact absurd (le_bot_iff.1 this) WithBot.coe_ne_bot
    · have hbt : b ≤ t := by
        have : (b : WithBot ℕ) ≤ last T j := Finset.le_max (mem_filter.2 ⟨hb, hj⟩)
        rw [h] at this; exact WithBot.coe_le_coe.1 this
      rw [h]
      refine last_eq (mem_insert_of_mem ht) htj fun s hs hsj => ?_
      rcases mem_insert.1 hs with rfl | hs
      · omega
      · have : (s : WithBot ℕ) ≤ last T j := Finset.le_max (mem_filter.2 ⟨hs, hsj⟩)
        rw [h] at this; exact WithBot.coe_le_coe.1 this
  have hsplit : ∑ j ∈ range N, (C (last T j) j - C (last (insert k T) j) j)
      = ∑ j ∈ Ico k b, (C (last T j) j - C k j) := by
    symm
    rw [← sum_subset (s₁ := Ico k b) (s₂ := range N)]
    · refine sum_congr rfl fun j hj => ?_
      obtain ⟨h1, h2⟩ := mem_Ico.1 hj
      rw [last_eq (mem_insert_self k T) h1 fun s hs hsj => ?_]
      rcases mem_insert.1 hs with rfl | hs
      · exact le_rfl
      · rcases hgap s hs with h | h <;> omega
    · intro j hj; have := mem_Ico.1 hj; exact mem_range.2 (by omega)
    · intro j _ hj
      rcases Nat.lt_or_ge j k with h | h
      · rw [last_insert_of_lt h, sub_self]
      · rw [hlate j (by by_contra hc; exact hj (mem_Ico.2 ⟨h, by omega⟩)), sub_self]
  rw [← hsplit, sum_sub_distrib]
  simp only [total, sum_insert hk]; ring

/-! ## Debts whose effects multiply -/

theorem prod_sub_prod_le {ι : Type*} [DecidableEq ι] (s : Finset ι) (A a : ι → ℝ)
    (h0 : ∀ i ∈ s, 0 ≤ a i) (h : ∀ i ∈ s, a i ≤ A i) :
    ∏ i ∈ s, A i - ∏ i ∈ s, a i ≤ ∑ i ∈ s, (A i - a i) * ∏ j ∈ s.erase i, A j := by
  induction s using Finset.induction_on with
  | empty => simp
  | insert x s hx ih =>
    have h0' : ∀ i ∈ s, 0 ≤ a i := fun i hi => h0 i (mem_insert_of_mem hi)
    have h' : ∀ i ∈ s, a i ≤ A i := fun i hi => h i (mem_insert_of_mem hi)
    have hle : ∏ i ∈ s, a i ≤ ∏ i ∈ s, A i := prod_le_prod₀ h0' h'
    have h1 := ih h0' h'
    have hxA := h x (mem_insert_self x s)
    have hx0 := h0 x (mem_insert_self x s)
    have h2 : ∑ i ∈ s, (A i - a i) * ∏ j ∈ (insert x s).erase i, A j
        = A x * ∑ i ∈ s, (A i - a i) * ∏ j ∈ s.erase i, A j := by
      rw [mul_sum]
      refine sum_congr rfl fun i hi => ?_
      have hne : i ≠ x := fun h => hx (h ▸ hi)
      rw [erase_insert_of_ne hne.symm, prod_insert fun h => hx (mem_of_mem_erase h)]; ring
    rw [sum_insert hx, erase_insert hx, h2, prod_insert hx, prod_insert hx]
    have h3 := mul_le_mul_of_nonneg_left h1 (hx0.trans hxA)
    have h4 := mul_le_mul_of_nonneg_right hxA (sub_nonneg.2 hle)
    linarith

/-- The cost of an item may be a product of one factor per kind of debt, with each task acting on
the factor of its own `kind`. If, at every item, tasks of one kind do not reinforce each other
and do not raise their factor, no tasks reinforce each other. -/
theorem noSynergy_prod {ι κ : Type*} [Fintype ι] [DecidableEq ι] (kind : κ → ι)
    (a : ι → Finset κ → ℕ → ℝ) (h0 : ∀ i T, ∀ j < N, 0 ≤ a i T j)
    (hle : ∀ i T, ∀ j < N, a i T j ≤ a i ∅ j)
    (hown : ∀ i T, a i T = a i (T.filter (kind · = i)))
    (hself : ∀ i, ∀ j < N, NoSynergyAt fun T => a i T j) :
    NoSynergy (fun T j => ∏ i, a i T j) N := by
  refine noSynergy_of_items fun j hj T => ?_
  have hA : ∀ i, 0 ≤ ∏ l ∈ univ.erase i, a l ∅ j := fun i => prod_nonneg fun l _ => h0 l _ j hj
  -- the saving of one task alone
  have one : ∀ k, ∏ i, a i ∅ j - ∏ i, a i {k} j
      = (a (kind k) ∅ j - a (kind k) {k} j) * ∏ l ∈ univ.erase (kind k), a l ∅ j := by
    intro k
    rw [← mul_prod_erase univ _ (mem_univ (kind k)),
      ← mul_prod_erase univ (fun i => a i {k} j) (mem_univ (kind k)), sub_mul]
    congr 2
    refine prod_congr rfl fun l hl => ?_
    rw [hown l {k}, filter_singleton, ite_eq_right (ne_of_mem_erase hl).symm]
  calc ∏ i, a i ∅ j - ∏ i, a i T j
      ≤ ∑ i, (a i ∅ j - a i T j) * ∏ l ∈ univ.erase i, a l ∅ j :=
        prod_sub_prod_le univ _ _ (fun i _ => h0 i T j hj) fun i _ => hle i T j hj
    _ ≤ ∑ i, (∑ k ∈ T.filter (kind · = i), (a i ∅ j - a i {k} j))
          * ∏ l ∈ univ.erase i, a l ∅ j := by
        refine sum_le_sum fun i _ => mul_le_mul_of_nonneg_right ?_ (hA i)
        rw [hown i T]; exact hself i j hj _
    _ = ∑ i, ∑ k ∈ T.filter (kind · = i), (∏ i, a i ∅ j - ∏ i, a i {k} j) := by
        refine sum_congr rfl fun i _ => ?_
        rw [sum_mul]
        refine sum_congr rfl fun k hk => ?_
        rw [one k, (mem_filter.1 hk).2]
    _ = ∑ k ∈ T, (∏ i, a i ∅ j - ∏ i, a i {k} j) := sum_fiberwise T kind _

/-- When the tasks of kind `i` in `T` are done; a task is a pair of a kind and a number of items. -/
def times {ι : Type*} [DecidableEq ι] (i : ι) (T : Finset (ι × ℕ)) : Finset ℕ :=
  (T.filter (·.1 = i)).image Prod.snd

/-- Several kinds of debt, each repaired in full by its own tasks, with effects that multiply.
Tasks of different kinds may be done at the same time. -/
theorem noSynergy_kinds {ι : Type*} [Fintype ι] [DecidableEq ι] {F : ι → WithBot ℕ → ℕ → ℝ}
    (h0 : ∀ i a j, 0 ≤ F i a j) (hF : ∀ i, ∀ j < N, ∀ k ≤ j, F i k j ≤ F i ⊥ j) :
    NoSynergy (fun (T : Finset (ι × ℕ)) j => ∏ i, F i (last (times i T) j) j) N := by
  have hne : ∀ i : ι, times i ∅ = ∅ := fun i => by simp [times]
  refine noSynergy_prod (κ := ι × ℕ) Prod.fst (fun i T j => F i (last (times i T) j) j)
    (fun i T j _ => h0 _ _ _)
    (fun i T j hj => ?_) (fun i T => ?_) (fun i j hj T => ?_)
  · rcases last_cases (times i T) j with h | ⟨k, -, hkj, h⟩
    · simp only [h, hne, last_empty, le_refl]
    · simp only [h, hne, last_empty]; exact hF i j hj k hkj
  · have : times i (T.filter (·.1 = i)) = times i T := by rw [times, filter_filter]; simp [times]
    simp only [this]
  · have h1 := noSynergyAt_full (C := fun a => F i a j) (hF i j hj) (times i T)
    simp only [hne] at h1 ⊢
    refine h1.trans ?_
    have hinj : Set.InjOn Prod.snd (T.filter (·.1 = i) : Set (ι × ℕ)) := by
      rintro ⟨x, k⟩ hx ⟨y, l⟩ hy hkl
      simp only [coe_filter, Set.mem_ofPred_eq] at hx hy hkl
      rw [Prod.mk.injEq]; exact ⟨hx.2.trans hy.2.symm, hkl⟩
    rw [times, sum_image hinj, sum_filter]
    refine sum_le_sum fun x _ => ?_
    by_cases hx : x.1 = i
    · simp [times, filter_singleton, hx]
    · simp [times, filter_singleton, hx]

/-! ## A case with synergy -/

/-- A cost set by the worse of two debts: each repair alone changes nothing, both together pay.
Checking one task at a time would miss this. -/
theorem synergy_example : ∃ (c : Finset ℕ → ℕ → ℝ) (m : ℕ → ℝ),
    (∀ k, ¬ total c m 4 {k} < total c m 4 ∅) ∧ total c m 4 {0, 1} < total c m 4 ∅ := by
  refine ⟨fun T j => max (if 0 ∈ T then 1 else 2) (if 1 ∈ T ∧ 1 ≤ j then 1 else 2), fun _ => 1,
    ?_, ?_⟩
  · intro k
    rw [one_task_iff, gain]
    by_cases h0 : k = 0
    · subst h0; norm_num
    · by_cases h1 : k = 1
      · subst h1; norm_num [sum_range_succ]
      · norm_num [Ne.symm h0, Ne.symm h1]
  · norm_num [total, sum_range_succ]

/-- The same with one kind of debt and partial repairs. The debt is worth two repairs, and the cost
stops rising at the debt of one: a single repair changes nothing, two of them pay. -/
theorem synergy_example_partial : ∃ (c : Finset ℕ → ℕ → ℝ) (m : ℕ → ℝ),
    (∀ k, ¬ total c m 4 {k} < total c m 4 ∅) ∧ total c m 4 {0, 1} < total c m 4 ∅ := by
  refine ⟨fun T j => 1 + min 1 (2 - ((T.filter (· ≤ j)).card : ℝ)), fun _ => 1, ?_, ?_⟩
  · intro k
    rw [one_task_iff, gain, sum_eq_zero]
    · norm_num
    · intro j _
      have h1 : ((({k} : Finset ℕ).filter (· ≤ j)).card : ℝ) ≤ 1 := by
        exact_mod_cast (card_filter_le _ _).trans (card_singleton k).le
      rw [min_eq_left (by simp : (1 : ℝ) ≤ 2 - ((∅ : Finset ℕ).filter (· ≤ j)).card),
        min_eq_left (by linarith), sub_self]
  · have h0 : ((({0, 1} : Finset ℕ).filter (· ≤ 0)).card : ℝ) = 1 := by
      exact_mod_cast (by decide : (({0, 1} : Finset ℕ).filter (· ≤ 0)).card = 1)
    have h : ∀ j, 1 ≤ j → ((({0, 1} : Finset ℕ).filter (· ≤ j)).card : ℝ) = 2 := by
      intro j hj
      rw [filter_true_of_mem (by intro x hx; simp at hx; omega)]
      norm_num
    simp only [total, sum_range_succ, sum_range_zero, h0, h 1 le_rfl, h 2 (by omega),
      h 3 (by omega), filter_empty, card_empty]
    norm_num

/-! ## Debts whose effects add up -/

/-- If each kind of debt adds its own amount to the cost of an item and each task acts on its own
kind only, the net saving is the sum of the net savings of the kinds, each taken alone. -/
theorem saving_split {ι : Type*} [Fintype ι] [DecidableEq ι] (u : ℕ → ℝ)
    (F : ι → Finset ℕ → ℕ → ℝ) (m : ι × ℕ → ℝ) (T : Finset (ι × ℕ)) :
    total (fun T j => u j + ∑ i, F i (times i T) j) m N ∅
        - total (fun T j => u j + ∑ i, F i (times i T) j) m N T
      = ∑ i, (total (F i) (fun k => m (i, k)) N ∅
          - total (F i) (fun k => m (i, k)) N (times i T)) := by
  have hne : ∀ i : ι, times i (∅ : Finset (ι × ℕ)) = ∅ := fun i => by simp [times]
  have hitems : ∑ j ∈ range N, (∑ i, F i ∅ j - ∑ i, F i (times i T) j)
      = ∑ i, ∑ j ∈ range N, (F i ∅ j - F i (times i T) j) := by
    rw [sum_comm]
    exact sum_congr rfl fun j _ => (sum_sub_distrib _ _).symm
  have htasks : ∑ k ∈ T, m k = ∑ i, ∑ k ∈ times i T, m (i, k) := by
    rw [← sum_fiberwise T Prod.fst m]
    refine sum_congr rfl fun i _ => ?_
    have hinj : Set.InjOn Prod.snd (T.filter (·.1 = i) : Set (ι × ℕ)) := by
      rintro ⟨x, k⟩ hx ⟨y, l⟩ hy hkl
      simp only [coe_filter, Set.mem_ofPred_eq] at hx hy hkl
      rw [Prod.mk.injEq]; exact ⟨hx.2.trans hy.2.symm, hkl⟩
    rw [times, sum_image hinj]
    refine sum_congr rfl fun x hx => ?_
    rw [← (mem_filter.1 hx).2]
  simp only [total_saving, gain, hne, add_sub_add_left_eq_sub]
  rw [hitems, htasks, ← sum_sub_distrib]

/-- A kind of maintenance that does not change any cost loses exactly what it costs. -/
theorem useless_kind {F : Finset ℕ → ℕ → ℝ} (h : ∀ T j, F T j = F ∅ j) (T : Finset ℕ) :
    total F m N ∅ - total F m N T = -∑ k ∈ T, m k := by
  rw [total_saving, gain, sum_eq_zero fun j _ => by rw [h T j, sub_self], zero_sub]

end AgentBudget
