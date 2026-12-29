import Mathlib.Probability.CentralLimitTheorem

/-!
# False triggers (section 3.5, Proposition 6 (a))

The metric is the mean of `q` sessions, compared with its true value `m`. Nothing has changed in
the codebase: the sessions are independent and identically distributed with coefficient of
variation `v`. The threshold is written as `θ = z * v / √q`, that is `z = θ * √q / v`.
-/

namespace AgentBudget

open MeasureTheory ProbabilityTheory Filter Finset
open scoped Topology

variable {Ω : Type*} [MeasurableSpace Ω] {P : Measure Ω} [IsProbabilityMeasure P] {X : ℕ → Ω → ℝ}

/-- The probability that the mean exceeds `(1 + θ) * m` tends to `1 - Φ (θ * √q / v)`. No
assumption on the distribution of a session is needed beyond a finite variance. -/
theorem false_trigger (hX : MemLp (X 0) 2 P) (hindep : iIndepFun X P)
    (hident : ∀ i, IdentDistrib (X i) (X 0) P P) {m v : ℝ} (hm : 0 < m) (hv : 0 < v)
    (hmean : ∫ ω, X 0 ω ∂P = m) (hvar : Var[X 0; P] = (v * m) ^ 2) (z : ℝ) :
    Tendsto (fun q : ℕ => P {ω | (1 + z * v / √q) * m < (∑ k ∈ range q, X k ω) / q}) atTop
      (𝓝 (gaussianReal 0 1 (Set.Ioi z))) := by
  have hvm : 0 < v * m := mul_pos hv hm
  set σ2 : NNReal := Var[X 0; P].toNNReal with hσ2
  have hσ2' : σ2 = NNReal.mk ((v * m) ^ 2) (sq_nonneg _) :=
    NNReal.eq (by rw [hσ2, hvar, Real.coe_toNNReal _ (sq_nonneg _)]; rfl)
  have hσne : σ2 ≠ 0 := by
    rw [hσ2, hvar]; exact (Real.toNNReal_pos.2 (by positivity)).ne'
  have hY : HasLaw (id : ℝ → ℝ) (gaussianReal 0 σ2) (gaussianReal 0 σ2) := HasLaw.id
  have clt := tendstoInDistribution_inv_sqrt_mul_sum_sub hY hX hindep hident
  have hfr : (gaussianReal 0 σ2) (frontier (Set.Ioi (z * (v * m)))) = 0 := by
    have := nullSingletonClass_gaussianReal (μ := 0) hσne
    rw [frontier_Ioi]; exact measure_singleton _
  have key := ProbabilityMeasure.tendsto_measure_of_null_frontier_of_tendsto' clt.tendsto
    (E := Set.Ioi (z * (v * m))) (by simpa using hfr)
  -- the limit, in units of the standard deviation
  have hlim : (gaussianReal 0 σ2) (Set.Ioi (z * (v * m))) = gaussianReal 0 1 (Set.Ioi z) := by
    have h1 := gaussianReal_map_const_mul (μ := 0) (v := 1) (v * m)
    rw [mul_zero, mul_one, ← hσ2'] at h1
    rw [← h1, Measure.map_apply (by fun_prop) measurableSet_Ioi]
    congr 1; ext x
    simp only [Set.mem_preimage, Set.mem_Ioi]
    rw [mul_comm z, mul_lt_mul_iff_right₀ hvm]
  simp only [Measure.coe_toProbabilityMeasure, Measure.map_id] at key
  rw [hlim] at key
  refine key.congr' ?_
  filter_upwards [eventually_gt_atTop 0] with q hq
  have hq' : (0 : ℝ) < q := by exact_mod_cast hq
  have hs : 0 < √(q : ℝ) := Real.sqrt_pos.2 hq'
  have hss : √(q : ℝ) * √q = q := Real.mul_self_sqrt hq'.le
  rw [Measure.map_apply_of_aemeasurable (clt.forall_aemeasurable q) measurableSet_Ioi]
  congr 1; ext ω
  simp only [Set.mem_preimage, Set.mem_Ioi, Set.mem_ofPred_eq, hmean]
  rw [lt_div_iff₀ hq', inv_mul_eq_div, lt_div_iff₀ hs]
  have : (1 + z * v / √q) * m * q = q * m + z * (v * m) * √q := by
    have : z * v / √q * q = z * v * √q := by
      rw [div_mul_eq_mul_div, div_eq_iff hs.ne', mul_assoc (z * v), hss]
    linear_combination m * this
  rw [this]
  constructor <;> intro h <;> linarith

end AgentBudget
