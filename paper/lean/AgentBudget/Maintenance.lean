import AgentBudget.Model
import Mathlib.Analysis.Real.Sqrt

/-!
# When does maintenance pay? (sections 3.1 to 3.3)
-/

namespace AgentBudget

variable {c₀ β μ : ℝ}

/-! ## Proposition 1: comparing deliveries by comparing costs -/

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

/-! ## Proposition 2: one maintenance task -/

/-- Maintain once after `k` items, then deliver `n` more. -/
def once (k n : ℕ) (Δ : ℝ) : List Step := work k ++ .repair Δ :: work n

theorem once_saving (k n : ℕ) (Δ : ℝ) :
    plain c₀ β (k + n) - cost c₀ β μ 0 (once k n Δ) = c₀ * (Δ * n - μ) := by
  rw [once, cost_append, premium_work, cost, plain, cost_work, cost_work, cost_work]
  push_cast; ring

/-- One task pays if and only if `Δ * n > μ`. -/
theorem once_pays_iff (hc : 0 < c₀) (k n : ℕ) (Δ : ℝ) :
    cost c₀ β μ 0 (once k n Δ) < plain c₀ β (k + n) ↔ μ < Δ * n := by
  rw [← sub_pos, once_saving, mul_pos_iff_of_pos_left hc, sub_pos]

/-- An extra full repair between two full repairs, `i` items after the first and `j` items
before the second, is worth `β * i * j`; whatever follows (`t`) is unaffected. -/
theorem extra_repair_saving (i j : ℕ) (t : List Step) :
    cost c₀ β μ 0 (work (i + j) ++ .repair (β * (i + j)) :: t)
      - cost c₀ β μ 0 (work i ++ .repair (β * i) :: (work j ++ .repair (β * j) :: t))
      = c₀ * (β * i * j - μ) := by
  simp only [cost_append, premium_work, cost, cost_work]
  have h₁ : (0 : ℝ) + β * ((i + j : ℕ) : ℝ) - β * (i + j) = 0 := by push_cast; ring
  have h₂ : (0 : ℝ) + β * i - β * i = 0 := by ring
  have h₃ : (0 : ℝ) + β * j - β * j = 0 := by ring
  rw [h₁, h₂, h₃]; push_cast; ring

/-- A full repair at some point `x` of a project of size `N` can pay only if `N > 2 √(μ/β)`. -/
theorem exists_timing_iff (hβ : 0 < β) (hμ : 0 ≤ μ) {N : ℝ} (hN : 0 ≤ N) :
    (∃ x, 0 ≤ x ∧ x ≤ N ∧ μ < β * x * (N - x)) ↔ 2 * √(μ / β) < N := by
  have hr : 0 ≤ μ / β := div_nonneg hμ hβ.le
  have key : 2 * √(μ / β) < N ↔ μ < β * (N / 2) * (N - N / 2) := by
    rw [show 2 * √(μ / β) < N ↔ √(μ / β) < N / 2 by constructor <;> intro h <;> linarith,
      Real.sqrt_lt hr (by positivity), div_lt_iff₀ hβ]
    constructor <;> intro h <;> nlinarith
  rw [key]
  constructor
  · rintro ⟨x, -, -, hx⟩
    nlinarith [mul_nonneg hβ.le (sq_nonneg (x - N / 2))]
  · exact fun h => ⟨N / 2, by linarith, by linarith, h⟩

/-! ## Proposition 3: any number of maintenance tasks -/

/-- Lengths of the runs of items between maintenance tasks; `a` items are already in the
current run. -/
def runs : ℕ → List Step → List ℕ
  | a, [] => [a]
  | a, .item :: s => runs (a + 1) s
  | a, .repair _ :: s => a :: runs 0 s

theorem length_runs (a : ℕ) (s : List Step) : (runs a s).length = repairs s + 1 := by
  induction s generalizing a with
  | nil => rfl
  | cons x s ih => cases x <;> simp [runs, repairs, ih]

theorem sum_runs (a : ℕ) (s : List Step) : (runs a s).sum = a + items s := by
  induction s generalizing a with
  | nil => simp [runs, items]
  | cons x s ih => cases x <;> simp [runs, items, ih]; omega

/-- Sum of the squared run lengths. -/
def sumSq (l : List ℕ) : ℝ := (l.map fun n : ℕ => (n : ℝ) ^ 2).sum

/-- A run of `L` items that starts clean costs at least `L + β L (L - 1) / 2`. -/
theorem cost_ge_runs (hc : 0 ≤ c₀) (s : List Step) (p : ℝ) (a : ℕ) (hp : β * a ≤ p)
    (hs : Sound β p s) :
    c₀ * ((items s : ℝ) + β / 2 * (sumSq (runs a s) - items s - (a : ℝ) ^ 2) + μ * repairs s)
      ≤ cost c₀ β μ p s := by
  induction s generalizing p a with
  | nil => simp [items, repairs, runs, sumSq, cost]
  | cons x s ih =>
    cases x with
    | item =>
      have h := ih (p + β) (a + 1) (by push_cast; linarith) hs
      have h' := mul_le_mul_of_nonneg_left hp hc
      simp only [items, repairs, runs, cost]
      push_cast at h ⊢
      nlinarith
    | repair δ =>
      have h := ih (p - δ) 0 (by simpa using hs.1) hs.2
      simp only [items, repairs, runs, cost, sumSq, List.map_cons, List.sum_cons] at h ⊢
      push_cast at h ⊢
      nlinarith

/-- Cauchy–Schwarz for the run lengths. -/
theorem sq_sum_le (l : List ℕ) : ((l.sum : ℕ) : ℝ) ^ 2 ≤ l.length * sumSq l := by
  induction l with
  | nil => simp [sumSq]
  | cons a l ih =>
    rcases Nat.eq_zero_or_pos l.length with h0 | hpos
    · rw [List.length_eq_zero_iff] at h0
      subst h0; simp [sumSq]
    · have hn : (0 : ℝ) < l.length := by exact_mod_cast hpos
      simp only [sumSq, List.map_cons, List.sum_cons, List.length_cons, Nat.cast_add, Nat.cast_one]
        at ih ⊢
      set S : ℝ := ((l.sum : ℕ) : ℝ)
      set Q : ℝ := (l.map fun n : ℕ => (n : ℝ) ^ 2).sum
      set n : ℝ := (l.length : ℝ)
      have key : 0 ≤ n * (n * (a : ℝ) ^ 2 + Q - 2 * a * S) := by
        nlinarith [sq_nonneg (n * (a : ℝ) - S)]
      have := nonneg_of_mul_nonneg_right key hn
      nlinarith

/-- Upper bound on what any schedule saves, by run lengths. -/
theorem saving_le_runs (hc : 0 ≤ c₀) {s : List Step} (hs : Sound β 0 s) :
    plain c₀ β (items s) - cost c₀ β μ 0 s
      ≤ c₀ * (β / 2 * ((items s : ℝ) ^ 2 - sumSq (runs 0 s)) - repairs s * μ) := by
  have h := cost_ge_runs (μ := μ) hc s 0 0 (by simp) hs
  rw [plain, cost_work]
  push_cast at h
  nlinarith

/-- Upper bound on what any schedule with `R` maintenance tasks saves. -/
theorem saving_le (hc : 0 ≤ c₀) (hβ : 0 ≤ β) {s : List Step} (hs : Sound β 0 s) :
    plain c₀ β (items s) - cost c₀ β μ 0 s
      ≤ repairs s * (c₀ * (β * (items s : ℝ) ^ 2 / (2 * (repairs s + 1)) - μ)) := by
  refine (saving_le_runs hc hs).trans ?_
  have h := sq_sum_le (runs 0 s)
  rw [sum_runs, length_runs, zero_add] at h
  push_cast at h
  have hR : (0 : ℝ) < repairs s + 1 := by positivity
  have h2 : (items s : ℝ) ^ 2 / (repairs s + 1) ≤ sumSq (runs 0 s) := by
    rw [div_le_iff₀ hR]; linarith
  have h3 : β / 2 * ((items s : ℝ) ^ 2 - sumSq (runs 0 s))
      ≤ β / 2 * ((items s : ℝ) ^ 2 - (items s : ℝ) ^ 2 / (repairs s + 1)) :=
    mul_le_mul_of_nonneg_left (by linarith) (by linarith)
  have h4 : β / 2 * ((items s : ℝ) ^ 2 - (items s : ℝ) ^ 2 / (repairs s + 1))
      = repairs s * (β * (items s : ℝ) ^ 2 / (2 * (repairs s + 1))) := by
    field_simp; ring
  calc c₀ * (β / 2 * ((items s : ℝ) ^ 2 - sumSq (runs 0 s)) - repairs s * μ)
      ≤ c₀ * (repairs s * (β * (items s : ℝ) ^ 2 / (2 * (repairs s + 1))) - repairs s * μ) :=
        mul_le_mul_of_nonneg_left (by linarith) hc
    _ = _ := by ring

/-! ## Corollary 1: when no maintenance is needed -/

/-- If `β ≤ 4 μ / N ^ 2`, no schedule with at least one maintenance task is cheaper. -/
theorem never_pays (hc : 0 ≤ c₀) (hβ : 0 ≤ β) (hμ : 0 ≤ μ) {s : List Step} (hs : Sound β 0 s)
    (hR : 1 ≤ repairs s) (h : β ≤ 4 * μ / (items s : ℝ) ^ 2) :
    plain c₀ β (items s) ≤ cost c₀ β μ 0 s := by
  have hb : β * (items s : ℝ) ^ 2 ≤ 4 * μ := by
    rcases Nat.eq_zero_or_pos (items s) with h0 | hpos
    · simp [h0]; linarith
    · have : (0 : ℝ) < (items s : ℝ) ^ 2 := by positivity
      rwa [le_div_iff₀ this] at h
  have hR' : (1 : ℝ) ≤ repairs s := by exact_mod_cast hR
  have h1 : β * (items s : ℝ) ^ 2 / (2 * (repairs s + 1)) ≤ μ := by
    rw [div_le_iff₀ (by positivity)]
    nlinarith
  have h2 := saving_le (μ := μ) hc hβ hs
  have h3 : (repairs s : ℝ) * (c₀ * (β * (items s : ℝ) ^ 2 / (2 * (repairs s + 1)) - μ)) ≤ 0 :=
    mul_nonpos_of_nonneg_of_nonpos (by positivity)
      (mul_nonpos_of_nonneg_of_nonpos hc (by linarith))
  linarith

/-- The same in terms of deliveries: a schedule that fits the budget delivers no more than
plain work does. -/
theorem never_delivers_more (hc : 0 ≤ c₀) (hβ : 0 ≤ β) (hμ : 0 ≤ μ) {S : ℝ} {N₀ : ℕ}
    (h₀ : Delivers (plain c₀ β) S N₀) {s : List Step} (hs : Sound β 0 s) (hR : 1 ≤ repairs s)
    (hS : cost c₀ β μ 0 s ≤ S) (h : β ≤ 4 * μ / (items s : ℝ) ^ 2) : items s ≤ N₀ :=
  h₀.2 ((never_pays hc hβ hμ hs hR h).trans hS)

theorem sound_work (p : ℝ) (n : ℕ) : Sound β p (work n) := by
  induction n generalizing p with
  | zero => simp [work, Sound]
  | succ n ih => simpa [work, List.replicate_succ, Sound] using ih (p + β)

theorem sound_append (p : ℝ) (s t : List Step) :
    Sound β p (s ++ t) ↔ Sound β p s ∧ Sound β (premium β p s) t := by
  induction s generalizing p with
  | nil => simp [Sound, premium]
  | cons a s ih => cases a <;> simp [Sound, premium, ih, and_assoc]

/-- The bound cannot be relaxed: just above it, one full repair in the middle pays. -/
theorem pays_above (hc : 0 < c₀) {m : ℕ} (hm : 0 < m)
    (h : 4 * μ / ((m + m : ℕ) : ℝ) ^ 2 < β) :
    ∃ s, Sound β 0 s ∧ items s = m + m ∧ repairs s = 1 ∧
      cost c₀ β μ 0 s < plain c₀ β (m + m) := by
  refine ⟨once m m (β * m), ?_, ?_, ?_, ?_⟩
  · rw [once, sound_append]
    refine ⟨sound_work _ _, ?_, sound_work _ _⟩
    rw [premium_work]; simp
  · simp [once, items_append, items]
  · simp [once, repairs_append, repairs]
  · rw [once_pays_iff hc]
    have hm' : (0 : ℝ) < m := by exact_mod_cast hm
    rw [div_lt_iff₀ (by positivity)] at h
    push_cast at h
    nlinarith

/-- With no effect of debt on cost (`β = 0`), every maintenance task is a pure loss of `μ c₀`. -/
theorem zero_debt (hc : 0 ≤ c₀) {s : List Step} (hs : Sound 0 0 s) :
    plain c₀ 0 (items s) + repairs s * (μ * c₀) ≤ cost c₀ 0 μ 0 s := by
  have := saving_le_runs (μ := μ) hc hs
  nlinarith

end AgentBudget
