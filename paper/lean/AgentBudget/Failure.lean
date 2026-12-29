import Mathlib.Analysis.SpecialFunctions.Log.Deriv

/-!
# Debt that acts through failures (section 3.7)

An implementation costs `I`; it fails with probability `f₁`. At most two debugging sessions
follow, each costing `lam * I` and failing with probability `f₂`.
-/

namespace AgentBudget

/-- Expected spending on one item, over the four outcomes. -/
def spend (I lam f₁ f₂ : ℝ) : ℝ :=
  (1 - f₁) * I + f₁ * (1 - f₂) * (I + lam * I)
    + f₁ * f₂ * (1 - f₂) * (I + 2 * lam * I) + f₁ * f₂ * f₂ * (I + 2 * lam * I)

/-- Probability that the item is delivered. -/
def pass (f₁ f₂ : ℝ) : ℝ := (1 - f₁) + f₁ * (1 - f₂) + f₁ * f₂ * (1 - f₂)

/-- Expected cost per delivered item. -/
noncomputable def perDelivered (I lam f₁ f₂ : ℝ) : ℝ := spend I lam f₁ f₂ / pass f₁ f₂

theorem perDelivered_eq (I lam f₁ f₂ : ℝ) :
    perDelivered I lam f₁ f₂ = I * (1 + lam * f₁ * (1 + f₂)) / (1 - f₁ * f₂ ^ 2) := by
  rw [perDelivered, spend, pass]; congr 1 <;> ring

/-- The relative growth rate of the cost per delivered item: input grows at relative rate `a`,
the failure probabilities at rates `g₁` and `g₂`. -/
theorem hasDerivAt_log_perDelivered {I f₁ f₂ : ℝ → ℝ} {lam a g₁ g₂ t : ℝ}
    (hI : HasDerivAt I (a * I t) t) (h₁ : HasDerivAt f₁ g₁ t) (h₂ : HasDerivAt f₂ g₂ t)
    (hpos : 0 < I t) (hs : 0 < 1 + lam * f₁ t * (1 + f₂ t)) (hp : 0 < 1 - f₁ t * f₂ t ^ 2) :
    HasDerivAt (fun x => Real.log (perDelivered (I x) lam (f₁ x) (f₂ x)))
      (a + lam * (g₁ * (1 + f₂ t) + f₁ t * g₂) / (1 + lam * f₁ t * (1 + f₂ t))
        + (g₁ * f₂ t ^ 2 + 2 * f₁ t * f₂ t * g₂) / (1 - f₁ t * f₂ t ^ 2)) t := by
  have hnum : HasDerivAt (fun x => 1 + lam * f₁ x * (1 + f₂ x))
      (lam * g₁ * (1 + f₂ t) + lam * f₁ t * g₂) t :=
    ((h₁.const_mul lam).mul (h₂.const_add 1)).const_add 1
  have hden : HasDerivAt (fun x => 1 - f₁ x * f₂ x ^ 2)
      (-(g₁ * f₂ t ^ 2 + f₁ t * (2 * f₂ t * g₂))) t := by
    have := (h₁.mul (h₂.pow 2)).const_sub 1
    simpa using this
  have hc : HasDerivAt
      (fun x => I x * (1 + lam * f₁ x * (1 + f₂ x)) / (1 - f₁ x * f₂ x ^ 2)) _ t :=
    (hI.mul hnum).div hden hp.ne'
  have hval : 0 < I t * (1 + lam * f₁ t * (1 + f₂ t)) / (1 - f₁ t * f₂ t ^ 2) := by positivity
  have hlog := hc.log hval.ne'
  simp only [perDelivered_eq]
  refine hlog.congr_deriv ?_
  have := hpos.ne'
  have := hs.ne'
  have := hp.ne'
  simp only [Pi.mul_apply]
  field_simp
  ring

end AgentBudget
