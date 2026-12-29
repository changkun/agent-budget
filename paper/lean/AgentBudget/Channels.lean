import AgentBudget.Maintenance

/-!
# Several kinds of debt (section 3.6)

`p i` is the premium caused by debt of kind `i`. Maintenance of kind `i` costs `μ i * c₀` and
changes `p i` only.
-/

namespace AgentBudget

open Finset

variable {ι : Type*} [Fintype ι] [DecidableEq ι]

inductive MStep (ι : Type*)
  | item
  | repair (i : ι) (δ : ℝ)

def mcost (c₀ : ℝ) (β μ : ι → ℝ) : (ι → ℝ) → List (MStep ι) → ℝ
  | _, [] => 0
  | p, .item :: s => c₀ * (1 + ∑ i, p i) + mcost c₀ β μ (p + β) s
  | p, .repair i δ :: s => c₀ * μ i + mcost c₀ β μ (Function.update p i (p i - δ)) s

/-- What the schedule looks like to debt of kind `i`: all items, and only its own maintenance. -/
def proj (i : ι) : List (MStep ι) → List Step
  | [] => []
  | .item :: s => .item :: proj i s
  | .repair j δ :: s => if j = i then .repair δ :: proj i s else proj i s

def mitems : List (MStep ι) → ℕ
  | [] => 0
  | .item :: s => mitems s + 1
  | .repair _ _ :: s => mitems s

omit [Fintype ι] in
theorem items_proj (i : ι) (s : List (MStep ι)) : items (proj i s) = mitems s := by
  induction s with
  | nil => rfl
  | cons a s ih =>
    cases a with
    | item => simp [proj, items, mitems, ih]
    | repair j δ => by_cases h : j = i <;> simp [proj, items, mitems, ih, h]

/-- The cost above `c₀` per item splits into one part per kind of debt. -/
theorem mcost_split (c₀ : ℝ) (β μ p : ι → ℝ) (s : List (MStep ι)) :
    mcost c₀ β μ p s - c₀ * mitems s
      = ∑ i, (cost c₀ (β i) (μ i) (p i) (proj i s) - c₀ * mitems s) := by
  induction s generalizing p with
  | nil => simp [mcost, mitems, proj, cost]
  | cons a s ih =>
    cases a with
    | item =>
      have h := ih (p + β)
      simp only [mcost, mitems, proj, cost, Pi.add_apply] at h ⊢
      have h2 : ∑ i, (c₀ * (1 + p i) + cost c₀ (β i) (μ i) (p i + β i) (proj i s)
            - c₀ * ((mitems s + 1 : ℕ) : ℝ))
          = c₀ * ∑ i, p i + ∑ i, (cost c₀ (β i) (μ i) (p i + β i) (proj i s) - c₀ * mitems s) := by
        rw [mul_sum, ← sum_add_distrib]
        refine sum_congr rfl fun i _ => ?_
        push_cast; ring
      rw [h2, ← h]; push_cast; ring
    | repair j δ =>
      have h := ih (Function.update p j (p j - δ))
      simp only [mcost, mitems]
      have h2 : ∀ i, cost c₀ (β i) (μ i) (p i) (proj i (.repair j δ :: s)) - c₀ * mitems s
          = (if i = j then c₀ * μ j else 0)
            + (cost c₀ (β i) (μ i) (Function.update p j (p j - δ) i) (proj i s)
              - c₀ * mitems s) := by
        intro i
        by_cases hij : i = j
        · subst hij; simp [proj, cost]; ring
        · simp [proj, hij, Ne.symm hij]
      simp_rw [h2]
      rw [sum_add_distrib, ← h, sum_ite_eq' univ j]
      simp; ring

/-- `N` items without maintenance. -/
def mplain (c₀ : ℝ) (β : ι → ℝ) (N : ℕ) : ℝ := mcost c₀ β 0 0 (List.replicate N .item)

omit [Fintype ι] in
theorem proj_work (i : ι) (N : ℕ) : proj i (List.replicate N (.item : MStep ι)) = work N := by
  induction N with
  | zero => rfl
  | succ n ih => simp [List.replicate_succ, proj, work, ih]

omit [Fintype ι] [DecidableEq ι] in
theorem mitems_work (N : ℕ) : mitems (List.replicate N (.item : MStep ι)) = N := by
  induction N with
  | zero => rfl
  | succ n ih => simp [List.replicate_succ, mitems, ih]

/-- Proposition 7: the total saving is the sum of the savings of each kind of maintenance, each
judged alone by the single-debt model. -/
theorem saving_split (c₀ : ℝ) (β μ : ι → ℝ) (s : List (MStep ι)) :
    mplain c₀ β (mitems s) - mcost c₀ β μ 0 s
      = ∑ i, (plain c₀ (β i) (mitems s) - cost c₀ (β i) (μ i) 0 (proj i s)) := by
  have h1 := mcost_split c₀ β 0 0 (List.replicate (mitems s) (.item : MStep ι))
  have h2 := mcost_split c₀ β μ 0 s
  simp only [mitems_work, proj_work, Pi.zero_apply] at h1 h2
  have h3 : mplain c₀ β (mitems s) - mcost c₀ β μ 0 s
      = (mplain c₀ β (mitems s) - c₀ * mitems s) - (mcost c₀ β μ 0 s - c₀ * mitems s) := by ring
  rw [h3, mplain, h1, h2, ← sum_sub_distrib]
  exact sum_congr rfl fun i _ => by rw [plain]; ring

/-- Debt that no maintenance repairs contributes nothing to the saving, whatever its `β`. -/
theorem unrepairable (c₀ b m : ℝ) {s : List Step} (h : repairs s = 0) :
    plain c₀ b (items s) - cost c₀ b m 0 s = 0 := by
  have : s = work (items s) := by
    induction s with
    | nil => rfl
    | cons a s ih =>
      cases a with
      | item => simp only [items, work, List.replicate_succ]; rw [← work, ← ih h]
      | repair δ => simp [repairs] at h
  rw [this, items_work, plain, cost_work, cost_work]; ring

end AgentBudget
