import AgentBudget.Model
import Mathlib.Algebra.Order.Floor.Semiring
import Mathlib.Analysis.Real.Sqrt

/-!
# The threshold rule (section 4)

The metric rises by `d` per item, fires at `θ` and falls back to `x` after maintenance, so the
first task comes after `L₁ = θ / d` items and later ones every `L₂ = (θ - x) / d` items.
Neither depends on what the debt costs.

Each task takes a lasting amount `Δ` off the cost of every later item and costs `μ`, both in the
same unit. The cost without maintenance is arbitrary.
-/

namespace AgentBudget

open Finset

variable {β μ Δ : ℝ} {m : ℕ → ℝ} {N : ℕ}

theorem fires_iff {d θ x k : ℝ} (hd : 0 < d) : θ ≤ x + d * k ↔ (θ - x) / d ≤ k := by
  rw [div_le_iff₀ hd]; constructor <;> intro h <;> linarith

/-! ## Net saving of the rule -/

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

/-- Net saving after the `r`-th task and before the next one, at `x` items. -/
noncomputable def net (Δ μ L₁ L₂ : ℝ) (r : ℕ) (x : ℝ) : ℝ :=
  r * (Δ * (x - L₁ - (r - 1) * L₂ / 2) - μ)

/-- Times at which the threshold rule fires: after `L₁` items, then every `L₂` items. -/
def ruleTimes (L₁ L₂ r : ℕ) : Finset ℕ := (range r).image fun i => L₁ + i * L₂

/-- The formula for the net saving follows from the item-by-item costs. -/
theorem rule_saving (u : ℕ → ℝ) (Δ μ : ℝ) {L₁ L₂ r : ℕ} (hL : 0 < L₂)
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

/-! ## Settling just before a trigger -/

/-- `N_θ` of the paper. -/
noncomputable def Ntheta (Δ μ L₁ L₂ : ℝ) : ℝ := 2 * μ / Δ + L₁ - L₂

theorem rule_pays_iff (u : ℕ → ℝ) (hΔ : 0 < Δ) {L₁ L₂ r : ℕ} (hL : 0 < L₂) (hr : 0 < r) :
    total (fun T j => u j - ∑ _k ∈ T.filter (· ≤ j), Δ) (fun _ => μ) (L₁ + r * L₂) (ruleTimes L₁ L₂ r)
        < total (fun T j => u j - ∑ _k ∈ T.filter (· ≤ j), Δ) (fun _ => μ) (L₁ + r * L₂) ∅
      ↔ Ntheta Δ μ L₁ L₂ < (L₁ + r * L₂ : ℕ) := by
  have hr' : (0 : ℝ) < r := by exact_mod_cast hr
  rw [← sub_pos, rule_saving u Δ μ hL fun i hi => by
      have := Nat.mul_le_mul_right L₂ hi.le; omega,
    net, Ntheta, mul_pos_iff_of_pos_left hr']
  push_cast
  have h : 2 * μ / Δ + (L₁ : ℝ) - L₂ < L₁ + r * L₂ ↔ 2 * μ / Δ < r * L₂ + L₂ := by
    constructor <;> intro h <;> linarith
  rw [h, div_lt_iff₀ hΔ]
  constructor <;> intro h <;> nlinarith

/-! ## The point from which the rule stays ahead -/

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

/-! ## Growth that maintenance cannot repair -/

/-- If the metric also rises by `u` per item for a reason that maintenance does not repair, then
from item `(θ - x) / u` on it is above the threshold even right after maintenance. -/
theorem always_fires {θ x u : ℝ} (hu : 0 < u) {k : ℝ} (hk : (θ - x) / u < k) {extra : ℝ}
    (he : 0 ≤ extra) : θ < x + u * k + extra := by
  rw [div_lt_iff₀ hu] at hk; linarith

end AgentBudget
