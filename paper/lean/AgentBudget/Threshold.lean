import AgentBudget.Maintenance
import Mathlib.Algebra.Order.Floor.Semiring

/-!
# The threshold rule (section 3.5)

The metric rises by `d` per item, fires at `θ` and falls back to `x` after maintenance, so the
first task comes after `L₁ = θ / d` items and later ones every `L₂ = (θ - x) / d` items.
Neither depends on what the debt costs.
-/

namespace AgentBudget

variable {c₀ β μ Δ : ℝ}

theorem fires_iff {d θ x k : ℝ} (hd : 0 < d) : θ ≤ x + d * k ↔ (θ - x) / d ≤ k := by
  rw [div_le_iff₀ hd]; constructor <;> intro h <;> linarith

/-- The rule's schedule after `q + 1` tasks: `L₁` items, then a task every `L₂` items, and `m`
items after the last task. -/
def ruleTail (Δ : ℝ) (L₂ m : ℕ) : ℕ → List Step
  | 0 => .repair Δ :: work m
  | q + 1 => .repair Δ :: (work L₂ ++ ruleTail Δ L₂ m q)

def ruleSteps (Δ : ℝ) (L₁ L₂ q m : ℕ) : List Step := work L₁ ++ ruleTail Δ L₂ m q

theorem items_ruleSteps (L₁ L₂ q m : ℕ) :
    items (ruleSteps Δ L₁ L₂ q m) = L₁ + q * L₂ + m := by
  have h : items (ruleTail Δ L₂ m q) = q * L₂ + m := by
    induction q with
    | zero => simp [ruleTail, items]
    | succ q ih => simp only [ruleTail, items, items_append, items_work, ih]; ring
  rw [ruleSteps, items_append, items_work, h]; ring

theorem repairs_ruleSteps (L₁ L₂ q m : ℕ) : repairs (ruleSteps Δ L₁ L₂ q m) = q + 1 := by
  have h : repairs (ruleTail Δ L₂ m q) = q + 1 := by
    induction q with
    | zero => simp [ruleTail, repairs]
    | succ q ih => simp [ruleTail, repairs, repairs_append, ih]
  rw [ruleSteps, repairs_append, repairs_work, h, zero_add]

/-- Net saving, in units of `c₀`, after the `r`-th task and before the next one, at `x` items. -/
noncomputable def net (Δ μ L₁ L₂ : ℝ) (r : ℕ) (x : ℝ) : ℝ :=
  r * (Δ * (x - L₁ - (r - 1) * L₂ / 2) - μ)

theorem cost_ruleTail (p : ℝ) (L₂ m q : ℕ) :
    cost c₀ β μ p (ruleTail Δ L₂ m q)
      = cost c₀ β μ p (work (q * L₂ + m))
        - c₀ * (Δ * (q * (q + 1) / 2 * L₂ + (q + 1) * m) - (q + 1) * μ) := by
  induction q generalizing p with
  | zero => rw [ruleTail, cost, cost_work, cost_work]; push_cast; ring
  | succ q ih =>
    rw [ruleTail, cost, cost_append, premium_work, ih, cost_work, cost_work, cost_work]
    push_cast; ring

/-- The formula for the net saving is what the item-by-item model gives. -/
theorem rule_saving (L₁ L₂ q m : ℕ) :
    plain c₀ β (L₁ + q * L₂ + m) - cost c₀ β μ 0 (ruleSteps Δ L₁ L₂ q m)
      = c₀ * net Δ μ L₁ L₂ (q + 1) (L₁ + q * L₂ + m : ℕ) := by
  rw [ruleSteps, cost_append, premium_work, cost_ruleTail, plain, cost_work, cost_work,
    cost_work, net]
  push_cast; ring

/-! ## Proposition 5 (a): settling just before a trigger -/

/-- `N_θ` of the paper. -/
noncomputable def Ntheta (Δ μ L₁ L₂ : ℝ) : ℝ := 2 * μ / Δ + L₁ - L₂

theorem rule_pays_iff (hc : 0 < c₀) (hΔ : 0 < Δ) (L₁ L₂ q : ℕ) :
    cost c₀ β μ 0 (ruleSteps Δ L₁ L₂ q L₂) < plain c₀ β (L₁ + (q + 1) * L₂)
      ↔ Ntheta Δ μ L₁ L₂ < (L₁ + (q + 1) * L₂ : ℕ) := by
  have hN : L₁ + (q + 1) * L₂ = L₁ + q * L₂ + L₂ := by ring
  rw [hN, ← sub_pos, rule_saving, mul_pos_iff_of_pos_left hc, net, Ntheta,
    mul_pos_iff_of_pos_left (by positivity)]
  push_cast
  have h : 2 * μ / Δ + (L₁ : ℝ) - L₂ < L₁ + q * L₂ + L₂
      ↔ 2 * μ / Δ < q * L₂ + 2 * L₂ := by constructor <;> intro h <;> linarith
  rw [h, div_lt_iff₀ hΔ]
  constructor <;> intro h <;> nlinarith

/-- With full repairs every `L` items, `N_θ = 2 μ / (β L)`. -/
theorem Ntheta_full (β μ L : ℝ) : Ntheta (β * L) μ L L = 2 * μ / (β * L) := by
  rw [Ntheta]; ring

/-! ## Proposition 5 (b): the point from which the rule stays ahead -/

/-- `ρ` of the paper: tasks needed before their price is recovered. -/
noncomputable def rho (Δ μ L₂ : ℝ) : ℝ := 2 * μ / (Δ * L₂)

/-- `N_B` of the paper. -/
noncomputable def NB (Δ μ L₁ L₂ : ℝ) : ℝ :=
  L₁ + μ / Δ + ((⌈rho Δ μ L₂⌉₊ : ℝ) - 1) * L₂ / 2

section
variable {L₁ L₂ : ℝ}

theorem rho_mul (hΔ : 0 < Δ) (hL : 0 < L₂) : rho Δ μ L₂ * L₂ = 2 * (μ / Δ) := by
  rw [rho]; field_simp

theorem rho_pos (hΔ : 0 < Δ) (hL : 0 < L₂) (hμ : 0 < μ) : 0 < rho Δ μ L₂ := by
  rw [rho]; positivity

/-- From `N_B` on, the rule is never behind, whatever the number `r` of tasks done. The interval
includes its left end, the moment when the `r`-th task has just been paid. -/
theorem stays_ahead (hΔ : 0 < Δ) (hL : 0 < L₂) {r : ℕ} (hr : 1 ≤ r) {x : ℝ}
    (hlo : L₁ + (r - 1) * L₂ ≤ x) (hhi : x ≤ L₁ + r * L₂) (hx : NB Δ μ L₁ L₂ ≤ x) :
    0 ≤ net Δ μ L₁ L₂ r x := by
  have hρ := rho_mul (μ := μ) hΔ hL
  have hceil := Nat.le_ceil (rho Δ μ L₂)
  set c := ⌈rho Δ μ L₂⌉₊ with hcdef
  have hμ' : μ = Δ * (μ / Δ) := by field_simp
  rw [net]
  refine mul_nonneg (Nat.cast_nonneg r) ?_
  suffices h : μ / Δ ≤ x - L₁ - (r - 1) * L₂ / 2 by
    have := mul_le_mul_of_nonneg_left h hΔ.le
    rw [← hμ'] at this; linarith
  rw [NB] at hx
  rcases lt_trichotomy r c with hlt | heq | hgt
  · -- fewer than `c` tasks: `N_B` lies beyond this interval
    exfalso
    have h1 : rho Δ μ L₂ > (c : ℝ) - 1 := by
      have : c - 1 < c := by omega
      have h2 := (Nat.lt_ceil (a := rho Δ μ L₂) (n := c - 1)).1 (by omega)
      have h3 : ((c - 1 : ℕ) : ℝ) = (c : ℝ) - 1 := by
        rw [Nat.cast_sub (by omega)]; simp
      linarith
    have h4 : (r : ℝ) ≤ (c : ℝ) - 1 := by
      have : r + 1 ≤ c := hlt
      have : ((r + 1 : ℕ) : ℝ) ≤ c := by exact_mod_cast this
      push_cast at this; linarith
    nlinarith
  · rw [heq]; linarith
  · have h4 : (c : ℝ) ≤ (r : ℝ) - 1 := by
      have : ((c + 1 : ℕ) : ℝ) ≤ r := by exact_mod_cast hgt
      push_cast at this; linarith
    nlinarith

/-- `N_B` falls in the interval after task number `⌈ρ⌉`, and just before it the rule is behind. -/
theorem behind_before (hΔ : 0 < Δ) (hL : 0 < L₂) (hμ : 0 < μ) :
    let r := ⌈rho Δ μ L₂⌉₊
    1 ≤ r ∧ L₁ + (r - 1) * L₂ < NB Δ μ L₁ L₂ ∧ NB Δ μ L₁ L₂ ≤ L₁ + r * L₂ ∧
      ∀ x < NB Δ μ L₁ L₂, net Δ μ L₁ L₂ r x < 0 := by
  intro r
  have hρ := rho_mul (μ := μ) hΔ hL
  have hρpos := rho_pos hΔ hL hμ
  have hr : 1 ≤ r := Nat.ceil_pos.2 hρpos
  have hr' : (1 : ℝ) ≤ r := by exact_mod_cast hr
  have hup : rho Δ μ L₂ ≤ r := Nat.le_ceil _
  have hdn : (r : ℝ) < rho Δ μ L₂ + 1 := Nat.ceil_lt_add_one hρpos.le
  refine ⟨hr, ?_, ?_, ?_⟩
  · rw [NB]; nlinarith
  · rw [NB]; nlinarith
  · intro x hx
    rw [NB] at hx
    rw [net]
    refine mul_neg_of_pos_of_neg (by linarith) ?_
    have hμ' : μ = Δ * (μ / Δ) := by field_simp
    have h : x - L₁ - ((r : ℝ) - 1) * L₂ / 2 < μ / Δ := by
      show x - L₁ - ((⌈rho Δ μ L₂⌉₊ : ℝ) - 1) * L₂ / 2 < μ / Δ
      linarith
    have := mul_lt_mul_of_pos_left h hΔ
    rw [← hμ'] at this; linarith

/-- Loose thresholds: the first task pays back before the second one is due. -/
theorem NB_loose (hΔ : 0 < Δ) (hL : 0 < L₂) (hμ : 0 < μ) (h : μ / Δ ≤ L₂ / 2) :
    NB Δ μ L₁ L₂ = L₁ + μ / Δ := by
  have hρ := rho_mul (μ := μ) hΔ hL
  have h1 : rho Δ μ L₂ ≤ 1 := by
    by_contra hlt
    push Not at hlt
    nlinarith
  have hc : ⌈rho Δ μ L₂⌉₊ = 1 := by
    refine le_antisymm (Nat.ceil_le.2 (by simpa using h1)) (Nat.ceil_pos.2 (rho_pos hΔ hL hμ))
  rw [NB, hc]; simp

/-- In general `N_B` lies between `N_θ + L₂ / 2` and `N_θ + L₂`. -/
theorem NB_bounds (hΔ : 0 < Δ) (hL : 0 < L₂) (hμ : 0 < μ) :
    Ntheta Δ μ L₁ L₂ + L₂ / 2 ≤ NB Δ μ L₁ L₂ ∧ NB Δ μ L₁ L₂ < Ntheta Δ μ L₁ L₂ + L₂ := by
  have hρ := rho_mul (μ := μ) hΔ hL
  have hup : rho Δ μ L₂ ≤ (⌈rho Δ μ L₂⌉₊ : ℝ) := Nat.le_ceil _
  have hdn := Nat.ceil_lt_add_one (rho_pos hΔ hL hμ).le
  have h2 : 2 * μ / Δ = 2 * (μ / Δ) := by ring
  rw [NB, Ntheta, h2]
  constructor <;> nlinarith

end

/-! ## Consequence 2: the interval that breaks even first -/

/-- The value the paper compares with the simulation, for full repairs every `L` items. -/
noncomputable def payback (β μ L : ℝ) : ℝ :=
  if μ / (β * L) ≤ L / 2 then L + μ / (β * L) else 2 * μ / (β * L) + L / 2

theorem payback_min (hβ : 0 < β) (hμ : 0 < μ) {L : ℝ} (hL : 0 < L) :
    payback β μ √(2 * μ / β) ≤ payback β μ L := by
  set t := √(2 * μ / β) with ht
  have htpos : 0 < t := Real.sqrt_pos.2 (by positivity)
  have ht2 : t ^ 2 = 2 * μ / β := Real.sq_sqrt (by positivity)
  have hm : μ = β * t ^ 2 / 2 := by rw [ht2]; field_simp
  have hdiv : ∀ y : ℝ, 0 < y → μ / (β * y) = t ^ 2 / (2 * y) := by
    intro y hy; rw [hm]; field_simp
  have hdiv2 : ∀ y : ℝ, 0 < y → 2 * μ / (β * y) = t ^ 2 / y := by
    intro y hy; rw [hm]; field_simp
  have hself : t ^ 2 / (2 * t) = t / 2 := by field_simp
  have hleft : payback β μ t = 3 / 2 * t := by
    rw [payback, hdiv t htpos, hself, ite_eq_left le_rfl]; ring
  rw [hleft, payback, hdiv L hL, hdiv2 L hL]
  split_ifs with h
  · have h1 : t ^ 2 ≤ L ^ 2 := by
      rw [div_le_iff₀ (by positivity)] at h; nlinarith
    have h2 : t ≤ L := by nlinarith
    have h3 : L + t ^ 2 / (2 * L) - 3 / 2 * t = (2 * L - t) * (L - t) / (2 * L) := by
      field_simp; ring
    have h4 : 0 ≤ (2 * L - t) * (L - t) / (2 * L) :=
      div_nonneg (mul_nonneg (by linarith) (by linarith)) (by positivity)
    linarith
  · push Not at h
    have h1 : L ^ 2 < t ^ 2 := by
      rw [lt_div_iff₀ (by positivity)] at h; nlinarith
    have h2 : L < t := by nlinarith
    have h3 : t ^ 2 / L + L / 2 - 3 / 2 * t = (2 * t - L) * (t - L) / (2 * L) := by
      field_simp; ring
    have h4 : 0 ≤ (2 * t - L) * (t - L) / (2 * L) :=
      div_nonneg (mul_nonneg (by linarith) (by linarith)) (by positivity)
    linarith

/-! ## Proposition 6 (b): growth that maintenance cannot repair -/

/-- If the metric also rises by `u` per item for a reason that maintenance does not repair, then
from item `(θ - x) / u` on it is above the threshold even right after maintenance. -/
theorem always_fires {θ x u : ℝ} (hu : 0 < u) {k : ℝ} (hk : (θ - x) / u < k) {extra : ℝ}
    (he : 0 ≤ extra) : θ < x + u * k + extra := by
  rw [div_lt_iff₀ hu] at hk; linarith

end AgentBudget
