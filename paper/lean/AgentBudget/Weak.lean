import AgentBudget.Threshold
import Mathlib.Data.Finset.Max

/-!
# The same conclusions from weaker assumptions (section 6)

A schedule `T` is a set of maintenance tasks. `c T j` is the expected cost of item `j` under
schedule `T`, and `m k` the cost of task `k`. `c` is an arbitrary function: items may differ in
size, cost may grow in any shape or fall, and maintenance may help some items and hurt others.

Items are numbered from 0. Where a task is a number `k`, it is done after `k` items, just before
item `k`.
-/

namespace AgentBudget

open Finset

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

/-! ## Without any assumption: the rule for one task -/

/-- One task pays if and only if the sum of its savings on later items exceeds its cost. This
replaces `Δ * n > μ`. -/
theorem one_task_iff (k : κ) : total c m N {k} < total c m N ∅ ↔ m k < gain c N {k} := by
  rw [← sub_pos, total_saving, sum_singleton, sub_pos]

/-! ## With `NoSynergy` only -/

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

/-! ## Two kinds of maintenance that satisfy it -/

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

/-! ## The assumption is needed -/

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

/-! ## The rate `β` as a bound, not an exact rate -/

section
variable {C : WithBot ℕ → ℕ → ℝ} {c₀ β μ D : ℝ}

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

/-- The project starts with the debt of `D` items. If removing the debt of `D + k` items lowers
the cost of any later item by at most `β (D + k) c₀` (cost may rise slowly, stop rising or fall),
and every task costs at least `μ c₀`, then `β ≤ 4 μ / (N + D) ^ 2` rules out every schedule. -/
theorem never_pays_of_rate_le (hc : 0 ≤ c₀) (hβ : 0 ≤ β) (hμ : 0 ≤ μ) (hN : 0 < N) (hD : 0 ≤ D)
    (hC : ∀ j < N, ∀ k ≤ j, C k j ≤ C ⊥ j)
    (hr : ∀ j < N, ∀ k ≤ j, C ⊥ j - C k j ≤ c₀ * (β * (D + k))) (hm : ∀ k, μ * c₀ ≤ m k)
    (h : β ≤ 4 * μ / (N + D) ^ 2) (T : Finset ℕ) :
    total (fun T j => C (last T j) j) m N ∅ ≤ total (fun T j => C (last T j) j) m N T := by
  have hN' : (0 : ℝ) < N := by exact_mod_cast hN
  rw [le_div_iff₀ (by positivity)] at h
  by_contra hlt
  push Not at hlt
  obtain ⟨k, hk⟩ := (some_schedule_pays_iff (noSynergy_full hC)).1 ⟨T, hlt⟩
  refine absurd hk (not_lt.2 ((?_ : _ ≤ μ * c₀).trans (hm k)))
  rcases le_total k N with hkN | hkN
  · rw [gain_full k hkN]
    calc ∑ j ∈ Ico k N, (C ⊥ j - C k j) ≤ ∑ _j ∈ Ico k N, c₀ * (β * (D + k)) :=
          sum_le_sum fun j hj => hr j (mem_Ico.1 hj).2 k (mem_Ico.1 hj).1
      _ = c₀ * (β * (D + k) * ((N : ℝ) - k)) := by
          rw [sum_const, Nat.card_Ico, nsmul_eq_mul, Nat.cast_sub hkN]; ring
      _ ≤ c₀ * μ := by
          refine mul_le_mul_of_nonneg_left ?_ hc
          nlinarith [mul_nonneg hβ (sq_nonneg (D + 2 * k - N))]
      _ = μ * c₀ := by ring
  · rw [gain_full_late k hkN]; positivity

/-- The same when repairs are never complete: the real cost under any schedule is at least what
full repairs at the same times would give. -/
theorem never_pays_partial (hc : 0 ≤ c₀) (hβ : 0 ≤ β) (hμ : 0 ≤ μ) (hN : 0 < N) (hD : 0 ≤ D)
    (hC : ∀ j < N, ∀ k ≤ j, C k j ≤ C ⊥ j)
    (hr : ∀ j < N, ∀ k ≤ j, C ⊥ j - C k j ≤ c₀ * (β * (D + k))) (hm : ∀ k, μ * c₀ ≤ m k)
    (h : β ≤ 4 * μ / (N + D) ^ 2) (h0 : ∀ j < N, c ∅ j = C ⊥ j)
    (hp : ∀ T, ∀ j < N, C (last T j) j ≤ c T j) (T : Finset ℕ) :
    total c m N ∅ ≤ total c m N T := by
  have h1 := never_pays_of_rate_le hc hβ hμ hN hD hC hr hm h T
  refine le_trans (le_of_eq ?_) (h1.trans ?_)
  · simp only [total, last_empty]
    exact congrArg (· + _) (sum_congr rfl fun j hj => h0 j (mem_range.1 hj))
  · exact add_le_add_left (sum_le_sum fun j hj => hp T j (mem_range.1 hj)) _

/-- Tasks may be decided on the way, from what has been observed. If the conditions hold for every
possible course `ω`, with probability `w ω`, no such rule lowers the expected cost. -/
theorem never_pays_adaptive {Ω : Type*} [Fintype Ω] (w : Ω → ℝ) (hw : ∀ ω, 0 ≤ w ω)
    {C : Ω → WithBot ℕ → ℕ → ℝ} (hc : 0 ≤ c₀) (hβ : 0 ≤ β) (hμ : 0 ≤ μ) (hN : 0 < N) (hD : 0 ≤ D)
    (hC : ∀ ω, ∀ j < N, ∀ k ≤ j, C ω k j ≤ C ω ⊥ j)
    (hr : ∀ ω, ∀ j < N, ∀ k ≤ j, C ω ⊥ j - C ω k j ≤ c₀ * (β * (D + k)))
    (hm : ∀ k, μ * c₀ ≤ m k) (h : β ≤ 4 * μ / (N + D) ^ 2) (T : Ω → Finset ℕ) :
    ∑ ω, w ω * total (fun T j => C ω (last T j) j) m N ∅
      ≤ ∑ ω, w ω * total (fun T j => C ω (last T j) j) m N (T ω) :=
  sum_le_sum fun ω _ => mul_le_mul_of_nonneg_left
    (never_pays_of_rate_le hc hβ hμ hN hD (hC ω) (hr ω) hm h (T ω)) (hw ω)

/-- The model of section 2 with full repairs is one case of this: its costs satisfy both
conditions on `C`, and without maintenance the totals agree. -/
theorem linear_case (hc : 0 ≤ c₀) (hβ : 0 ≤ β) :
    let C : WithBot ℕ → ℕ → ℝ := fun a j => c₀ * (1 + β * ((j : ℝ) - (a.unbotD 0 : ℕ)))
    (∀ j < N, ∀ k : ℕ, k ≤ j → C k j ≤ C ⊥ j) ∧
      (∀ j < N, ∀ k : ℕ, k ≤ j → C ⊥ j - C k j ≤ c₀ * (β * (0 + k))) ∧
      total (fun T j => C (last T j) j) m N ∅ = plain c₀ β N := by
  intro C
  refine ⟨fun j _ k _ => ?_, fun j _ k _ => ?_, ?_⟩
  · have : 0 ≤ c₀ * (β * k) := by positivity
    simp only [C, WithBot.unbotD_bot, unbotD_natCast, Nat.cast_zero]; linarith
  · simp only [C, WithBot.unbotD_bot, unbotD_natCast, Nat.cast_zero]; linarith
  · rw [plain_eq_sum, total, sum_empty, add_zero]
    exact sum_congr rfl fun j _ => by simp [C, last_empty]

/-- If debt raises the cost by at least that much, one full repair in the middle pays above the
same bound. -/
theorem pays_of_rate_ge (hc : 0 < c₀) {M : ℕ} (hM : 0 < M)
    (hr : ∀ j, M ≤ j → j < M + M → c₀ * (β * M) ≤ C ⊥ j - C M j) (hm : m M ≤ μ * c₀)
    (h : 4 * μ / ((M + M : ℕ) : ℝ) ^ 2 < β) :
    total (fun T j => C (last T j) j) m (M + M) {M}
      < total (fun T j => C (last T j) j) m (M + M) ∅ := by
  have hM' : (0 : ℝ) < M := by exact_mod_cast hM
  rw [div_lt_iff₀ (by positivity)] at h
  push_cast at h
  rw [one_task_iff, gain_full M (by omega)]
  calc m M ≤ μ * c₀ := hm
    _ < c₀ * (β * M) * M := by nlinarith
    _ = ∑ _j ∈ Ico M (M + M), c₀ * (β * M) := by
        rw [sum_const, Nat.card_Ico, nsmul_eq_mul, Nat.add_sub_cancel]; ring
    _ ≤ _ := sum_le_sum fun j hj => hr j (mem_Ico.1 hj).1 (mem_Ico.1 hj).2

end

/-! ## Any shape of growth: compare the two halves -/

/-- The project starts clean and all items are of the same size. The cost above clean is `h a` for
an item that follows `a` items since the last full repair.
With `h` nondecreasing, the middle is the best time for a single repair, and it saves the excess
of the second half minus the excess of the first half. -/
theorem half_test {h : ℕ → ℝ} (hh : Monotone h) (M k : ℕ) :
    gain (fun T j => h (j - (last T j).unbotD 0)) (M + M) {k}
        ≤ ∑ j ∈ range M, h (M + j) - ∑ j ∈ range M, h j ∧
      gain (fun T j => h (j - (last T j).unbotD 0)) (M + M) {M}
        = ∑ j ∈ range M, h (M + j) - ∑ j ∈ range M, h j := by
  -- the saving of a repair before item `k`, as partial sums
  have key : ∀ k ≤ M + M, gain (fun T j => h (j - (last T j).unbotD 0)) (M + M) {k}
      = ∑ j ∈ range (M + M), h j - ∑ j ∈ range k, h j - ∑ j ∈ range (M + M - k), h j := by
    intro k hk
    have h1 := gain_full (C := fun a j => h (j - a.unbotD 0)) k hk
    simp only [WithBot.unbotD_bot, unbotD_natCast, Nat.sub_zero] at h1
    rw [h1, sum_sub_distrib, sum_Ico_eq_sum_range (fun j => h (j - k))]
    simp only [Nat.add_sub_cancel_left]
    rw [← sum_range_add_sum_Ico h hk]; ring
  have hsplit : ∑ j ∈ range (M + M), h j = ∑ j ∈ range M, h j + ∑ j ∈ range M, h (M + j) :=
    sum_range_add h M M
  have hmid : gain (fun T j => h (j - (last T j).unbotD 0)) (M + M) {M}
      = ∑ j ∈ range M, h (M + j) - ∑ j ∈ range M, h j := by
    rw [key M (by omega), hsplit, Nat.add_sub_cancel]; ring
  refine ⟨?_, hmid⟩
  -- moving the repair by `d` items away from the middle cannot help
  have shift : ∀ d ≤ M, 2 * ∑ j ∈ range M, h j
      ≤ ∑ j ∈ range (M - d), h j + ∑ j ∈ range (M + d), h j := by
    intro d hd
    have h1 : ∑ j ∈ range M, h j
        = ∑ j ∈ range (M - d), h j + ∑ j ∈ range d, h (M - d + j) := by
      rw [← sum_range_add, Nat.sub_add_cancel hd]
    have h2 : ∑ j ∈ range d, h (M - d + j) ≤ ∑ j ∈ range d, h (M + j) :=
      sum_le_sum fun j _ => hh (by omega)
    rw [sum_range_add]; linarith
  rcases le_total k M with hk | hk
  · have h1 := shift (M - k) (by omega)
    rw [Nat.sub_sub_self hk, show M + (M - k) = M + M - k by omega] at h1
    rw [key k (by omega), hsplit]; linarith
  · rcases le_total k (M + M) with hk2 | hk2
    · have h1 := shift (k - M) (by omega)
      rw [show M - (k - M) = M + M - k by omega, show M + (k - M) = k by omega] at h1
      rw [key k hk2, hsplit]; linarith
    · have h0 := gain_full_late (C := fun a j => h (j - a.unbotD 0)) k hk2
      rw [h0, ← sum_sub_distrib]
      exact sum_nonneg fun j _ => sub_nonneg.2 (hh (by omega))

/-- So with full repairs and any nondecreasing `h`, some schedule pays if and only if the second
half costs more than the first half by more than one maintenance task. -/
theorem some_schedule_pays_iff_half {h : ℕ → ℝ} (hh : Monotone h) (M : ℕ) (μ₀ : ℝ) :
    (∃ T, total (fun T j => h (j - (last T j).unbotD 0)) (fun _ => μ₀) (M + M) T
        < total (fun T j => h (j - (last T j).unbotD 0)) (fun _ => μ₀) (M + M) ∅)
      ↔ μ₀ < ∑ j ∈ range M, h (M + j) - ∑ j ∈ range M, h j := by
  have hns : NoSynergy (fun T j => h (j - (last T j).unbotD 0)) (M + M) :=
    noSynergy_full (C := fun a j => h (j - a.unbotD 0)) fun j _ k _ => hh (by
      rw [unbotD_natCast, WithBot.unbotD_bot]; omega)
  rw [some_schedule_pays_iff hns]
  constructor
  · rintro ⟨k, hk⟩; exact hk.trans_le (half_test hh M k).1
  · intro hk; exact ⟨M, by rw [(half_test hh M M).2]; exact hk⟩

/-! ## The threshold rule without linear growth -/

/-- If every task takes off a lasting amount, the saving is exact for any schedule, any cost `u`
without maintenance and any task cost. -/
theorem lasting_saving (u δ : ℕ → ℝ) {T : Finset ℕ} (hT : ∀ k ∈ T, k ≤ N) :
    total (fun T j => u j - ∑ k ∈ T.filter (· ≤ j), δ k) m N ∅
        - total (fun T j => u j - ∑ k ∈ T.filter (· ≤ j), δ k) m N T
      = ∑ k ∈ T, (δ k * ((N : ℝ) - k) - m k) := by
  rw [total_saving, sum_sub_distrib]
  congr 1
  simp only [gain, filter_empty, sum_empty, sub_zero, sub_sub_cancel, sum_filter]
  rw [sum_comm]
  refine sum_congr rfl fun k hk => ?_
  rw [← sum_filter]
  have : (range N).filter (k ≤ ·) = Ico k N := by ext j; simp [and_comm]
  rw [this, sum_const, Nat.card_Ico, nsmul_eq_mul, Nat.cast_sub (hT k hk)]; ring

/-- Times at which the threshold rule fires: after `L₁` items, then every `L₂` items. -/
def ruleTimes (L₁ L₂ r : ℕ) : Finset ℕ := (range r).image fun i => L₁ + i * L₂

/-- The formula behind Proposition 5 holds for any cost without maintenance, so its break-even
points do too. Only a lasting drop `Δ` is needed. -/
theorem rule_saving_any_growth (u : ℕ → ℝ) (Δ μ : ℝ) {L₁ L₂ r : ℕ} (hL : 0 < L₂)
    (hN : ∀ i < r, L₁ + i * L₂ ≤ N) :
    total (fun T j => u j - ∑ _k ∈ T.filter (· ≤ j), Δ) (fun _ => μ) N ∅
        - total (fun T j => u j - ∑ _k ∈ T.filter (· ≤ j), Δ) (fun _ => μ) N (ruleTimes L₁ L₂ r)
      = net Δ μ L₁ L₂ r N := by
  have hinj : Set.InjOn (fun i => L₁ + i * L₂) (range r : Set ℕ) := by
    intro a _ b _ hab
    have : a * L₂ = b * L₂ := by simpa using hab
    exact Nat.eq_of_mul_eq_mul_right hL this
  rw [lasting_saving u (fun _ => Δ) (by
    intro k hk
    obtain ⟨i, hi, rfl⟩ := mem_image.1 hk
    exact hN i (mem_range.1 hi)), ruleTimes, sum_image hinj, net]
  clear hN hinj
  induction r with
  | zero => simp
  | succ r ih => rw [sum_range_succ, ih]; push_cast; ring

/-- If the drops are at least `Δ` and the tasks cost at most `μ`, the rule does at least as well
as the formula says; so the break-even points become upper bounds. -/
theorem lasting_saving_ge (u δ : ℕ → ℝ) (Δ μ : ℝ) {T : Finset ℕ} (hT : ∀ k ∈ T, k ≤ N)
    (hδ : ∀ k ∈ T, Δ ≤ δ k) (hm : ∀ k ∈ T, m k ≤ μ) :
    ∑ k ∈ T, (Δ * ((N : ℝ) - k) - μ)
      ≤ total (fun T j => u j - ∑ k ∈ T.filter (· ≤ j), δ k) m N ∅
        - total (fun T j => u j - ∑ k ∈ T.filter (· ≤ j), δ k) m N T := by
  rw [lasting_saving u δ hT]
  refine sum_le_sum fun k hk => ?_
  have h1 : (0 : ℝ) ≤ (N : ℝ) - k := sub_nonneg.2 (by exact_mod_cast hT k hk)
  have h2 := mul_le_mul_of_nonneg_right (hδ k hk) h1
  linarith [hm k hk]

end AgentBudget
