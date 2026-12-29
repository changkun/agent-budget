import AgentBudget.Bounds
import AgentBudget.Threshold
import Mathlib.Analysis.Real.Sqrt
import Mathlib.Analysis.Normed.Group.Continuity
import Mathlib.Analysis.Normed.Group.Real
import Mathlib.Topology.Algebra.Order.Field

/-!
# A worked example: cost that rises in a straight line (section 5.1)

All items have the same size, the project starts clean, each delivered item raises the cost of the
next one by `β c₀`, and each task is a full repair that costs `μ c₀`.
-/

namespace AgentBudget

open Finset Filter Topology

variable {c₀ β μ : ℝ} {m : ℕ → ℝ} {N : ℕ}

/-- Cost of an item, given the most recent repair. -/
def linC (c₀ β : ℝ) (a : WithBot ℕ) (j : ℕ) : ℝ := c₀ * (1 + β * ((j : ℝ) - (a.unbotD 0 : ℕ)))

/-- Cost of item `j` under the schedule `T`. -/
def lin (c₀ β : ℝ) (T : Finset ℕ) (j : ℕ) : ℝ := linC c₀ β (last T j) j

/-- Total cost without maintenance. -/
def plain (c₀ β : ℝ) (N : ℕ) : ℝ := ∑ j ∈ range N, lin c₀ β ∅ j

theorem lin_empty (j : ℕ) : lin c₀ β ∅ j = c₀ * (1 + β * j) := by
  simp [lin, linC, last_empty]

theorem total_empty (c : Finset ℕ → ℕ → ℝ) (m : ℕ → ℝ) (N : ℕ) :
    total c m N ∅ = ∑ j ∈ range N, c ∅ j := by simp [total]

/-! ## One repair, and the bound -/

/-- One repair before item `k` saves `β k` on each of the remaining `N - k` items. -/
theorem lin_gain {k : ℕ} (hk : k ≤ N) :
    gain (lin c₀ β) N {k} = c₀ * (β * k * ((N : ℝ) - k)) := by
  have h : gain (lin c₀ β) N {k} = ∑ j ∈ Ico k N, (linC c₀ β ⊥ j - linC c₀ β k j) :=
    gain_full (C := linC c₀ β) k hk
  rw [h, sum_congr rfl (g := fun _ => c₀ * (β * k)) fun j _ => by
    simp only [linC, WithBot.unbotD_bot, unbotD_natCast, Nat.cast_zero]; ring]
  rw [sum_const, Nat.card_Ico, nsmul_eq_mul, Nat.cast_sub hk]; ring

/-- No schedule pays if `β ≤ 4 μ / N ^ 2`. -/
theorem lin_never_pays (hc : 0 ≤ c₀) (hβ : 0 ≤ β) (hμ : 0 ≤ μ) (hN : 0 < N)
    (h : β ≤ 4 * μ / (N : ℝ) ^ 2) (T : Finset ℕ) :
    total (lin c₀ β) (fun _ => μ * c₀) N ∅ ≤ total (lin c₀ β) (fun _ => μ * c₀) N T := by
  have hbk : ∀ k : ℕ, 0 ≤ c₀ * (β * k) := fun k => by positivity
  refine never_pays_of_rate_le (C := linC c₀ β) (D := 0) hc hβ hμ hN le_rfl
    (fun j _ k _ => ?_) (fun j _ k _ => ?_) (fun _ => le_rfl) (by simpa using h) T
  · have := hbk k
    simp only [linC, WithBot.unbotD_bot, unbotD_natCast, Nat.cast_zero]; linarith
  · simp only [linC, WithBot.unbotD_bot, unbotD_natCast, Nat.cast_zero]; linarith

/-- For an even number of items the bound is exact. -/
theorem lin_pays_iff (hc : 0 < c₀) (hβ : 0 ≤ β) (hμ : 0 ≤ μ) {M : ℕ} (hM : 0 < M) :
    (∃ T, total (lin c₀ β) (fun _ => μ * c₀) (M + M) T
        < total (lin c₀ β) (fun _ => μ * c₀) (M + M) ∅) ↔ 4 * μ / ((M + M : ℕ) : ℝ) ^ 2 < β := by
  constructor
  · rintro ⟨T, hT⟩
    by_contra h
    exact absurd hT (not_lt.2 (lin_never_pays hc.le hβ hμ (by omega) (not_lt.1 h) T))
  · intro h
    refine ⟨{M}, pays_of_rate_ge (C := linC c₀ β) hc hM (fun j _ _ => ?_) le_rfl h⟩
    simp only [linC, WithBot.unbotD_bot, unbotD_natCast, Nat.cast_zero]; linarith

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

/-! ## Quadratic growth without maintenance -/

theorem plain_eq (N : ℕ) : plain c₀ β N = c₀ * (N + β * N * (N - 1) / 2) := by
  rw [plain, sum_congr rfl fun j _ => lin_empty j]
  induction N with
  | zero => simp
  | succ N ih => rw [sum_range_succ, ih]; push_cast; ring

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

/-! ## A full repair every `L` items -/

/-- Repairs after `L`, `2 L`, ..., `R L` items. -/
def everyL (L R : ℕ) : Finset ℕ := ruleTimes L L R

theorem mem_everyL {L R k : ℕ} : k ∈ everyL L R ↔ ∃ i < R, k = (i + 1) * L := by
  simp only [everyL, ruleTimes, mem_image, mem_range]
  constructor <;> rintro ⟨i, hi, h⟩ <;> exact ⟨i, hi, by rw [add_mul, one_mul] at *; omega⟩

theorem last_everyL {L R j : ℕ} (hL : 0 < L) (hj : j < (R + 1) * L) :
    (last (everyL L R) j).unbotD 0 = j / L * L := by
  have hq : j / L < R + 1 := Nat.div_lt_of_lt_mul (by rwa [mul_comm])
  have hle : j / L * L ≤ j := Nat.div_mul_le_self j L
  rcases Nat.eq_zero_or_pos (j / L) with h0 | hpos
  · have : last (everyL L R) j = ⊥ := by
      rcases last_cases (everyL L R) j with h | ⟨k, hk, hkj, -⟩
      · exact h
      · obtain ⟨i, -, rfl⟩ := mem_everyL.1 hk
        have h1 : j < L := (Nat.div_eq_zero_iff_lt hL).1 h0
        have h2 : L ≤ (i + 1) * L := Nat.le_mul_of_pos_left L (by omega)
        omega
    rw [this, h0]; simp
  · rw [last_eq (k := j / L * L) (mem_everyL.2 ⟨j / L - 1, by omega, by
      rw [Nat.sub_add_cancel hpos]⟩) hle fun t ht htj => ?_, unbotD_natCast]
    obtain ⟨i, -, rfl⟩ := mem_everyL.1 ht
    exact Nat.mul_le_mul_right L ((Nat.le_div_iff_mul_le hL).2 htj)

/-- Average cost per item, in units of `c₀`. -/
noncomputable def average (β μ L : ℝ) : ℝ := 1 + β * (L - 1) / 2 + μ / L

theorem periodic_cost {L : ℕ} (hL : 0 < L) (R : ℕ) :
    total (lin c₀ β) (fun _ => μ * c₀) (R * L) (everyL L R)
      = (R * L : ℕ) * (c₀ * average β μ L) := by
  have hL' : (L : ℝ) ≠ 0 := by exact_mod_cast hL.ne'
  have hinj : Set.InjOn (fun i => L + i * L) (range R : Set ℕ) := by
    intro a _ b _ hab
    have : a * L = b * L := by simpa using hab
    exact Nat.eq_of_mul_eq_mul_right hL this
  have hcard : (everyL L R).card = R := by
    rw [everyL, ruleTimes, card_image_of_injOn hinj, card_range]
  have hitem : ∀ j ∈ range (R * L), lin c₀ β (everyL L R) j = c₀ * (1 + β * (j % L : ℕ)) := by
    intro j hj
    have hj' : j < (R + 1) * L := by
      have := mem_range.1 hj; rw [add_mul]; omega
    rw [lin, linC, last_everyL hL hj']
    have h1 : ((j / L * L : ℕ) : ℝ) + (j % L : ℕ) = j := by
      have := Nat.div_add_mod' j L; exact_mod_cast this
    rw [← h1]; ring
  have hsum : ∀ R : ℕ, ∑ j ∈ range (R * L), c₀ * (1 + β * (j % L : ℕ))
      = R * (c₀ * (L + β * L * (L - 1) / 2)) := by
    intro R
    induction R with
    | zero => simp
    | succ R ih =>
      rw [add_mul, one_mul, sum_range_add, ih]
      have h2 : ∑ x ∈ range L, c₀ * (1 + β * ((R * L + x) % L : ℕ)) = plain c₀ β L := by
        rw [plain]
        refine sum_congr rfl fun x hx => ?_
        rw [lin_empty, Nat.add_comm, Nat.add_mul_mod_self_right, Nat.mod_eq_of_lt (mem_range.1 hx)]
      rw [h2, plain_eq]; push_cast; ring
  rw [total, sum_congr rfl hitem, hsum, sum_const, hcard, nsmul_eq_mul, average]
  push_cast
  field_simp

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

/-! ## The excess below the bound -/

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
theorem recovered_le (hc : 0 ≤ c₀) (hβ : 0 ≤ β) {k : ℕ} (hk : k ≤ N) (hN : 0 < N) :
    gain (lin c₀ β) N {k} * (2 * ((N : ℝ) - 1)) ≤ N * (plain c₀ β N - c₀ * N) := by
  rw [lin_gain hk, plain_eq]
  have h1 : (1 : ℝ) ≤ N := by exact_mod_cast hN
  have h2 : 0 ≤ c₀ * β * ((N : ℝ) - 1) * ((N : ℝ) - 2 * k) ^ 2 := by
    have : (0 : ℝ) ≤ (N : ℝ) - 1 := by linarith
    positivity
  nlinarith

/-! ## The threshold rule in this example -/

/-- Here every repair takes the lasting amount `β L c₀` off the cost of all later items, so the
results on the threshold rule apply with `Δ = β L`. -/
theorem lin_everyL {L R j : ℕ} (hL : 0 < L) (hj : j < (R + 1) * L) :
    lin c₀ β (everyL L R) j
      = lin c₀ β ∅ j - ∑ _k ∈ (everyL L R).filter (· ≤ j), β * L * c₀ := by
  have hq : j / L ≤ R := Nat.lt_succ_iff.1 (Nat.div_lt_of_lt_mul (by rwa [mul_comm]))
  have hset : (everyL L R).filter (· ≤ j) = everyL L (j / L) := by
    ext k
    simp only [mem_filter, mem_everyL]
    constructor
    · rintro ⟨⟨i, -, rfl⟩, h⟩; exact ⟨i, (Nat.le_div_iff_mul_le hL).2 h, rfl⟩
    · rintro ⟨i, hi, rfl⟩
      exact ⟨⟨i, by omega, rfl⟩, (Nat.le_div_iff_mul_le hL).1 hi⟩
  have hinj : Set.InjOn (fun i => L + i * L) (range (j / L) : Set ℕ) := by
    intro a _ b _ hab
    have : a * L = b * L := by simpa using hab
    exact Nat.eq_of_mul_eq_mul_right hL this
  have hcard : (everyL L (j / L)).card = j / L := by
    rw [everyL, ruleTimes, card_image_of_injOn hinj, card_range]
  rw [hset, sum_const, hcard, nsmul_eq_mul, lin_empty, lin, linC, last_everyL hL hj]
  push_cast; ring

/-- With full repairs every `L` items, `N_θ = 2 μ / (β L)`. -/
theorem Ntheta_full (β μ L : ℝ) : Ntheta (β * L) μ L L = 2 * μ / (β * L) := by
  rw [Ntheta]; ring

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

end AgentBudget
