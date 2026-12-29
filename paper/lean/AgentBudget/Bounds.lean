import AgentBudget.Model

/-!
# When no schedule pays, and the test by halves (section 3.4 and 3.5)
-/

namespace AgentBudget

open Finset

variable {c : Finset ℕ → ℕ → ℝ} {m : ℕ → ℝ} {N : ℕ}

/-! ## A bound on how fast cost may rise -/

section
variable {C : WithBot ℕ → ℕ → ℝ} {c₀ β μ D : ℝ}

/-- The project starts with the debt of `D` items. If removing the debt of `D + k` items lowers
the cost of any later item by at most `β (D + k) c₀` (cost may rise slowly, stop rising or fall),
and every task costs at least `μ c₀`, no schedule pays when no single `β (D + k) (N - k)` is
above `μ`. -/
theorem never_pays_of_rate (hc : 0 ≤ c₀) (hμ : 0 ≤ μ)
    (hC : ∀ j < N, ∀ k ≤ j, C k j ≤ C ⊥ j)
    (hr : ∀ j < N, ∀ k ≤ j, C ⊥ j - C k j ≤ c₀ * (β * (D + k))) (hm : ∀ k, μ * c₀ ≤ m k)
    (h : ∀ k ≤ N, β * (D + k) * ((N : ℝ) - k) ≤ μ) (T : Finset ℕ) :
    total (fun T j => C (last T j) j) m N ∅ ≤ total (fun T j => C (last T j) j) m N T := by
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
      _ ≤ c₀ * μ := mul_le_mul_of_nonneg_left (h k hkN) hc
      _ = μ * c₀ := by ring
  · rw [gain_full_late k hkN]; positivity

/-- `β ≤ 4 μ / (N + D) ^ 2` is enough. -/
theorem never_pays_of_rate_le (hc : 0 ≤ c₀) (hβ : 0 ≤ β) (hμ : 0 ≤ μ) (hN : 0 < N) (hD : 0 ≤ D)
    (hC : ∀ j < N, ∀ k ≤ j, C k j ≤ C ⊥ j)
    (hr : ∀ j < N, ∀ k ≤ j, C ⊥ j - C k j ≤ c₀ * (β * (D + k))) (hm : ∀ k, μ * c₀ ≤ m k)
    (h : β ≤ 4 * μ / (N + D) ^ 2) (T : Finset ℕ) :
    total (fun T j => C (last T j) j) m N ∅ ≤ total (fun T j => C (last T j) j) m N T := by
  have hN' : (0 : ℝ) < N := by exact_mod_cast hN
  rw [le_div_iff₀ (by positivity)] at h
  refine never_pays_of_rate hc hμ hC hr hm (fun k _ => ?_) T
  nlinarith [mul_nonneg hβ (sq_nonneg (D + 2 * k - N))]

/-- With at least as much inherited debt as items to do, `β ≤ μ / (N D)` is enough. -/
theorem never_pays_of_rate_le_inherited (hc : 0 ≤ c₀) (hβ : 0 ≤ β) (hμ : 0 ≤ μ) (hN : 0 < N)
    (hD : N ≤ D) (hC : ∀ j < N, ∀ k ≤ j, C k j ≤ C ⊥ j)
    (hr : ∀ j < N, ∀ k ≤ j, C ⊥ j - C k j ≤ c₀ * (β * (D + k))) (hm : ∀ k, μ * c₀ ≤ m k)
    (h : β ≤ μ / (N * D)) (T : Finset ℕ) :
    total (fun T j => C (last T j) j) m N ∅ ≤ total (fun T j => C (last T j) j) m N T := by
  have hN' : (0 : ℝ) < N := by exact_mod_cast hN
  have hD' : 0 < D := hN'.trans_le hD
  rw [le_div_iff₀ (by positivity)] at h
  refine never_pays_of_rate hc hμ hC hr hm (fun k _ => ?_) T
  have hk : (0 : ℝ) ≤ k := Nat.cast_nonneg k
  nlinarith [mul_nonneg hβ (mul_nonneg hk (sub_nonneg.2 hD)), mul_nonneg hβ (mul_nonneg hk hk)]

/-- Maintenance may also slow the debt that builds up after it, and tasks may help each other. If
item `j` never carries more than `β (D + j) c₀` of debt that maintenance can take away, no
schedule pays when all of that debt together costs no more than one task. -/
theorem never_pays_of_total_le (hc : 0 ≤ c₀) (hμ : 0 ≤ μ)
    (hr : ∀ T, ∀ j < N, c ∅ j - c T j ≤ c₀ * (β * (D + j))) (hm : ∀ k, μ * c₀ ≤ m k)
    (h : β * (N * (N - 1) + 2 * D * N) ≤ 2 * μ) (T : Finset ℕ) :
    total c m N ∅ ≤ total c m N T := by
  have hm0 : ∀ k, 0 ≤ m k := fun k => (mul_nonneg hμ hc).trans (hm k)
  rcases T.eq_empty_or_nonempty with rfl | ⟨k, hk⟩
  · exact le_rfl
  rw [← sub_nonpos, total_saving, sub_nonpos]
  have hsum : ∀ n : ℕ, ∑ j ∈ range n, c₀ * (β * (D + j)) = c₀ * (β * (n * (n - 1) + 2 * D * n)) / 2 := by
    intro n
    induction n with
    | zero => simp
    | succ n ih => rw [sum_range_succ, ih]; push_cast; ring
  calc gain c N T ≤ ∑ j ∈ range N, c₀ * (β * (D + j)) :=
        sum_le_sum fun j hj => hr T j (mem_range.1 hj)
    _ = c₀ * (β * (N * (N - 1) + 2 * D * N)) / 2 := hsum N
    _ ≤ μ * c₀ := by nlinarith [mul_le_mul_of_nonneg_left h hc]
    _ ≤ m k := hm k
    _ ≤ ∑ k ∈ T, m k := single_le_sum (fun i _ => hm0 i) hk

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

end AgentBudget
