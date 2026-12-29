import Mathlib.Algebra.BigOperators.Intervals
import Mathlib.Basic.Real.Basic
import Mathlib.Tactic.FieldSimp
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Positivity.Basic
import Mathlib.Tactic.Ring

/-!
# The cost model (section 2 of the paper)

Work is a list of steps. The state is the premium `p`: the next item costs `c₀ * (1 + p)`.

* Assumption 1 and 2: every item raises the premium by `β`.
* Assumption 3: a maintenance task costs `μ * c₀` and lowers the current premium by `δ`;
  later items still raise it by `β`.
* Assumption 4: the total cost is the sum over the steps.

Everything else in this library is proved from these definitions.
-/

namespace AgentBudget

/-- One step of work: deliver an item, or do one maintenance task that lowers the premium by `δ`. -/
inductive Step
  | item
  | repair (δ : ℝ)

/-- Total cost of the steps when the current premium is `p`. -/
def cost (c₀ β μ : ℝ) : ℝ → List Step → ℝ
  | _, [] => 0
  | p, .item :: s => c₀ * (1 + p) + cost c₀ β μ (p + β) s
  | p, .repair δ :: s => c₀ * μ + cost c₀ β μ (p - δ) s

/-- Premium after the steps. -/
def premium (β : ℝ) : ℝ → List Step → ℝ
  | p, [] => p
  | p, .item :: s => premium β (p + β) s
  | p, .repair δ :: s => premium β (p - δ) s

/-- Number of items delivered. -/
def items : List Step → ℕ
  | [] => 0
  | .item :: s => items s + 1
  | .repair _ :: s => items s

/-- Number of maintenance tasks. -/
def repairs : List Step → ℕ
  | [] => 0
  | .item :: s => repairs s
  | .repair _ :: s => repairs s + 1

/-- Maintenance never brings the cost of an item below that of the clean codebase. -/
def Sound (β : ℝ) : ℝ → List Step → Prop
  | _, [] => True
  | p, .item :: s => Sound β (p + β) s
  | p, .repair δ :: s => 0 ≤ p - δ ∧ Sound β (p - δ) s

/-- `n` items without maintenance. -/
abbrev work (n : ℕ) : List Step := List.replicate n .item

/-- Cost of `N` items without any maintenance, starting from the clean codebase. -/
def plain (c₀ β : ℝ) (N : ℕ) : ℝ := cost c₀ β 0 0 (work N)

variable {c₀ β μ : ℝ}

theorem cost_append (p : ℝ) (s t : List Step) :
    cost c₀ β μ p (s ++ t) = cost c₀ β μ p s + cost c₀ β μ (premium β p s) t := by
  induction s generalizing p with
  | nil => simp [cost, premium]
  | cons a s ih => cases a <;> simp [cost, premium, ih, add_assoc]

theorem premium_append (p : ℝ) (s t : List Step) :
    premium β p (s ++ t) = premium β (premium β p s) t := by
  induction s generalizing p with
  | nil => rfl
  | cons a s ih => cases a <;> simp [premium, ih]

theorem items_append (s t : List Step) : items (s ++ t) = items s + items t := by
  induction s with
  | nil => simp [items]
  | cons a s ih => cases a <;> simp [items, ih]; omega

theorem repairs_append (s t : List Step) : repairs (s ++ t) = repairs s + repairs t := by
  induction s with
  | nil => simp [repairs]
  | cons a s ih => cases a <;> simp [repairs, ih]; omega

@[simp] theorem items_work (n : ℕ) : items (work n) = n := by
  induction n with
  | zero => rfl
  | succ n ih => simpa [work, List.replicate_succ, items] using ih

@[simp] theorem repairs_work (n : ℕ) : repairs (work n) = 0 := by
  induction n with
  | zero => rfl
  | succ n ih => simpa [work, List.replicate_succ, repairs] using ih

theorem premium_work (p : ℝ) (n : ℕ) : premium β p (work n) = p + β * n := by
  induction n generalizing p with
  | zero => simp [work, premium]
  | succ n ih =>
    have := ih (p + β)
    simp only [work, List.replicate_succ, premium] at this ⊢
    rw [this]; push_cast; ring

/-- Arithmetic series: `n` items in a row from premium `p`. -/
theorem cost_work (p : ℝ) (n : ℕ) :
    cost c₀ β μ p (work n) = c₀ * (n * (1 + p) + β * n * (n - 1) / 2) := by
  induction n generalizing p with
  | zero => simp [work, cost]
  | succ n ih =>
    have := ih (p + β)
    simp only [work, List.replicate_succ, cost] at this ⊢
    rw [this]; push_cast; ring

/-- The model as a sum: item `j + 1` costs `c₀ * (1 + β * j)`. -/
theorem plain_eq_sum (N : ℕ) : plain c₀ β N = ∑ j ∈ Finset.range N, c₀ * (1 + β * j) := by
  induction N with
  | zero => simp [plain, work, cost]
  | succ n ih =>
    rw [Finset.sum_range_succ, ← ih, plain, plain, cost_work, cost_work]
    push_cast; ring

/-- If every price rises by the same factor, so does the cost of every schedule. -/
theorem cost_price (g p : ℝ) (s : List Step) :
    cost (g * c₀) β μ p s = g * cost c₀ β μ p s := by
  induction s generalizing p with
  | nil => simp [cost]
  | cons a s ih => cases a <;> simp only [cost, ih] <;> ring

end AgentBudget
