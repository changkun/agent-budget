import AgentBudget.Maintenance
import Mathlib.Analysis.Normed.Group.Continuity
import Mathlib.Analysis.Normed.Group.Real
import Mathlib.Topology.Algebra.Order.Field

/-!
# How cost grows (section 3.4)
-/

namespace AgentBudget

open Filter Topology

variable {c₀ β μ : ℝ}

/-! ## Proposition 4 (a): quadratic growth without maintenance -/

theorem plain_eq (N : ℕ) : plain c₀ β N = c₀ * (N + β * N * (N - 1) / 2) := by
  rw [plain, cost_work]; ring

/-- Deliveries under budget `S` stay within a constant of `√(2 S / (β c₀))`. -/
theorem delivered_near_sqrt (hc : 0 < c₀) (hβ : 0 < β) {S : ℝ} (hS : 0 ≤ S) {N : ℕ}
    (h : Delivers (plain c₀ β) S N) :
    |(N : ℝ) - √(2 * S / (β * c₀))| ≤ 1 + 1 / β := by
  set x := √(2 * S / (β * c₀)) with hx
  have hx0 : 0 ≤ x := Real.sqrt_nonneg _
  have hx2 : x ^ 2 = 2 * S / (β * c₀) := Real.sq_sqrt (by positivity)
  have hSx : S = c₀ * (β * x ^ 2 / 2) := by rw [hx2]; field_simp
  have hb : 0 < 1 / β := by positivity
  have hbb : β * (1 / β) = 1 := by field_simp
  have hN0 : (0 : ℝ) ≤ N := Nat.cast_nonneg N
  have lo : N + β * N * (N - 1) / 2 ≤ β * x ^ 2 / 2 := by
    have h1 : plain c₀ β N ≤ S := h.1
    rw [plain_eq, hSx] at h1
    exact le_of_mul_le_mul_left h1 hc
  have hi : β * x ^ 2 / 2 < (N + 1) + β * (N + 1) * N / 2 := by
    have h1 : ¬ plain c₀ β (N + 1) ≤ S := fun h' => absurd (h.2 h') (by omega)
    rw [plain_eq, hSx, not_le] at h1
    have h2 := lt_of_mul_lt_mul_left h1 hc.le
    push_cast at h2
    linarith
  rw [abs_le]
  constructor
  · -- `x ≤ N + 1 + 1 / β`
    by_contra hlt
    push Not at hlt
    have h1 : (N : ℝ) + 1 + 1 / β < x := by linarith
    have h2 : ((N : ℝ) + 1 + 1 / β) ^ 2 < x ^ 2 := by
      apply pow_lt_pow_left₀ h1 (by positivity) (by norm_num)
    have h3 : β * ((N : ℝ) + 1 + 1 / β) ^ 2 < β * x ^ 2 := mul_lt_mul_of_pos_left h2 hβ
    have h4 : β * ((N : ℝ) + 1 + 1 / β) ^ 2
        = β * (N + 1) ^ 2 + 2 * (N + 1) * (β * (1 / β)) + (β * (1 / β)) * (1 / β) := by ring
    rw [h4, hbb] at h3
    nlinarith
  · -- `N ≤ x + 1`
    by_contra hlt
    push Not at hlt
    have h1 : x + 1 < N := by linarith
    have h2 : x ^ 2 < ((N : ℝ) - 1) ^ 2 := by
      apply pow_lt_pow_left₀ (by linarith) hx0 (by norm_num)
    have h3 : β * x ^ 2 < β * ((N : ℝ) - 1) ^ 2 := mul_lt_mul_of_pos_left h2 hβ
    nlinarith [mul_nonneg hβ.le hx0]

theorem tendsto_sqrt_budget (hc : 0 < c₀) (hβ : 0 < β) :
    Tendsto (fun S : ℝ => √(2 * S / (β * c₀))) atTop atTop := by
  refine Real.tendsto_sqrt_atTop.comp ?_
  have : (fun S : ℝ => 2 * S / (β * c₀)) = fun S => (2 / (β * c₀)) * S := by ext; ring
  rw [this]
  exact tendsto_id.const_mul_atTop (by positivity)

/-- For large budgets, deliveries are `√(2 S / (β c₀))` up to a factor that tends to 1. -/
theorem delivered_asymptotic (hc : 0 < c₀) (hβ : 0 < β) {N : ℝ → ℕ}
    (h : ∀ S, 0 ≤ S → Delivers (plain c₀ β) S (N S)) :
    Tendsto (fun S => (N S : ℝ) / √(2 * S / (β * c₀))) atTop (𝓝 1) := by
  have hx := tendsto_sqrt_budget hc hβ
  have h0 : Tendsto (fun S => (1 + 1 / β) / √(2 * S / (β * c₀))) atTop (𝓝 0) :=
    hx.const_div_atTop (1 + 1 / β)
  have h1 : Tendsto (fun S => (N S : ℝ) / √(2 * S / (β * c₀)) - 1) atTop (𝓝 0) := by
    refine squeeze_zero_norm' ?_ h0
    filter_upwards [eventually_ge_atTop 0, hx.eventually_gt_atTop 0] with S hS hpos
    have h2 := delivered_near_sqrt hc hβ hS (h S hS)
    generalize √(2 * S / (β * c₀)) = x at hpos h2 ⊢
    rw [Real.norm_eq_abs, div_sub_one hpos.ne', abs_div, abs_of_pos hpos]
    exact div_le_div_of_nonneg_right h2 hpos.le
  simpa using h1.add_const 1

/-- Doubling a large budget multiplies deliveries by `√2`, about 41% more. -/
theorem delivered_double (hc : 0 < c₀) (hβ : 0 < β) {N : ℝ → ℕ}
    (h : ∀ S, 0 ≤ S → Delivers (plain c₀ β) S (N S)) :
    Tendsto (fun S => (N (2 * S) : ℝ) / N S) atTop (𝓝 √2) := by
  have h1 := delivered_asymptotic hc hβ h
  have h2 : Tendsto (fun S : ℝ => 2 * S) atTop atTop := tendsto_id.const_mul_atTop (by norm_num)
  have h3 := ((h1.comp h2).div h1 one_ne_zero).mul_const √2
  rw [div_one, one_mul] at h3
  refine h3.congr' ?_
  filter_upwards [(tendsto_sqrt_budget hc hβ).eventually_gt_atTop 0] with S hpos
  have hs : √(2 * (2 * S) / (β * c₀)) = √2 * √(2 * S / (β * c₀)) := by
    rw [← Real.sqrt_mul (by norm_num)]; congr 1; ring
  have h2' : √2 ≠ 0 := by positivity
  simp only [Function.comp, Pi.div_apply]
  rw [hs]
  rcases eq_or_ne (N S : ℝ) 0 with h0 | h0
  · simp [h0]
  · field_simp

/-- `√2` is 1.41 to two decimals. -/
theorem sqrt_two_bounds : (1.41 : ℝ) < √2 ∧ √2 < 1.42 := by
  constructor
  · rw [Real.lt_sqrt (by norm_num)]; norm_num
  · rw [Real.sqrt_lt' (by norm_num)]; norm_num

/-! ## Proposition 4 (b): linear growth with a full repair every `L` items -/

/-- `R` rounds of `L` items followed by a full repair. -/
def periodic (β : ℝ) (L : ℕ) : ℕ → List Step
  | 0 => []
  | R + 1 => work L ++ .repair (β * L) :: periodic β L R

/-- Average cost per item, in units of `c₀`. -/
noncomputable def average (β μ L : ℝ) : ℝ := 1 + β * (L - 1) / 2 + μ / L

theorem periodic_cost {L : ℕ} (hL : 0 < L) (R : ℕ) :
    cost c₀ β μ 0 (periodic β L R) = (R * L : ℕ) * (c₀ * average β μ L) := by
  have hL' : (L : ℝ) ≠ 0 := by exact_mod_cast hL.ne'
  induction R with
  | zero => simp [periodic, cost]
  | succ R ih =>
    rw [periodic, cost_append, cost_work, premium_work, cost,
      show (0 : ℝ) + β * L - β * L = 0 by ring, ih, average]
    push_cast
    field_simp
    ring

theorem periodic_items (L R : ℕ) : items (periodic β L R) = R * L := by
  induction R with
  | zero => simp [periodic, items]
  | succ R ih => rw [periodic, items_append, items_work, items, ih]; ring

/-- The average is lowest at the interval `√(2 μ / β)`. -/
theorem average_min (hβ : 0 < β) (hμ : 0 < μ) {L : ℝ} (hL : 0 < L) :
    average β μ √(2 * μ / β) ≤ average β μ L := by
  set t := √(2 * μ / β) with ht
  have htpos : 0 < t := Real.sqrt_pos.2 (by positivity)
  have ht2 : t ^ 2 = 2 * μ / β := Real.sq_sqrt (by positivity)
  have hm : μ = β * t ^ 2 / 2 := by rw [ht2]; field_simp
  have : average β μ L - average β μ t = β * (L - t) ^ 2 / (2 * L) := by
    rw [average, average, hm]; field_simp; ring
  have h2 : 0 ≤ β * (L - t) ^ 2 / (2 * L) := by positivity
  linarith

/-! ## Proposition 4 (c): the excess below the bound -/

/-- Below `4 μ / N ^ 2`, debt costs less in total than two maintenance tasks. -/
theorem excess_lt_two_tasks (hc : 0 < c₀) (hβ : 0 ≤ β) (hμ : 0 < μ) {N : ℕ} (hN : 0 < N)
    (h : β ≤ 4 * μ / (N : ℝ) ^ 2) : plain c₀ β N - c₀ * N < 2 * (μ * c₀) := by
  have hN' : (1 : ℝ) ≤ N := by exact_mod_cast hN
  rw [le_div_iff₀ (by positivity)] at h
  have key : β * N * (N - 1) / 2 < 2 * μ := by
    rcases hβ.eq_or_lt with h0 | h0
    · rw [← h0]; simp; linarith
    · nlinarith
  rw [plain_eq]
  nlinarith

/-- One full repair recovers at most `N / (2 (N - 1))` of the excess: about half. -/
theorem recovered_le (hc : 0 ≤ c₀) (hβ : 0 ≤ β) (k n : ℕ) :
    (plain c₀ β (k + n) - cost c₀ β μ 0 (once k n (β * k)) + c₀ * μ) * (2 * ((k + n : ℕ) - 1 : ℝ))
      ≤ (k + n : ℕ) * (plain c₀ β (k + n) - c₀ * (k + n : ℕ)) := by
  rw [once_saving, plain_eq]
  push_cast
  rcases Nat.eq_zero_or_pos (k + n) with h0 | hpos
  · obtain ⟨rfl, rfl⟩ : k = 0 ∧ n = 0 := by omega
    simp
  · have h1 : (1 : ℝ) ≤ (k : ℝ) + n := by exact_mod_cast hpos
    have h2 : 0 ≤ c₀ * β * ((k : ℝ) + n - 1) * ((k : ℝ) - n) ^ 2 := by
      have : (0 : ℝ) ≤ (k : ℝ) + n - 1 := by linarith
      positivity
    nlinarith

end AgentBudget
