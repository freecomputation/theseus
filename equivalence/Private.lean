import Lean

/- Independent lower bound for *private* transfer at a known generation.
   The successor can use only the transferred code and a common next input
   to determine the next (first sector, stream word). -/
namespace PrivateChannel

abbrev Word := Fin 4294967296

structure Register where
  stream : Word
  cursor : Nat

abbrev Mix := Nat → Word → Word → Word

-- Inputs can set the next stream word arbitrarily from each old word.
def Steerable (mix : Mix) : Prop :=
  ∀ (g : Nat) (old target : Word), ∃ input, mix g old input = target

-- A single common probe distinguishes all earlier stream words.
def Observable (mix : Mix) : Prop :=
  ∀ (g : Nat) (a b : Word), mix g a 0 = mix g b 0 → a = b

inductive Reach (mix : Mix) : Nat → Register → Prop where
  | start : Reach mix 0 ⟨0, 0⟩
  | step {g : Nat} {w : Word} {c : Nat}
      (prior : Reach mix g ⟨w, c⟩) (i : Word) (extra : Nat) (h : extra ≤ 1) :
      Reach mix (g+1) ⟨mix g w i, (c + 1 + extra) % 8⟩

variable {mix : Mix}

-- Realize k two-sector requests in g rounds. When g is positive we can
-- force the final stream word with the last input independently of k.
theorem totals (hs : Steerable mix) (g k : Nat) (hk : k ≤ g) (target : Word) :
    ∃ w, (0 < g → w = target) ∧ Reach mix g ⟨w, (g+k)%8⟩ := by
  induction g generalizing k with
  | zero =>
    have h : k = 0 := by omega
    subst k
    exact ⟨0, by intro h; omega, Reach.start⟩
  | succ g ih =>
    let e := min k 1
    have small : e ≤ 1 := by dsimp only [e]; omega
    have prior : k - e ≤ g := by dsimp only [e]; omega
    obtain ⟨old, _, hr⟩ := ih (k-e) prior
    obtain ⟨i, hi⟩ := hs g old target
    have hstep := Reach.step hr i e small
    have hc : ((g + (k-e))%8 + 1 + e)%8 = (g+1+k)%8 := by dsimp only [e]; omega
    rw [hi, hc] at hstep
    exact ⟨target, fun _ => rfl, hstep⟩

theorem reachable (hs : Steerable mix) (g : Nat) (hg : 7 ≤ g)
    (w : Word) (c : Nat) (hc : c < 8) : Reach mix g ⟨w, c⟩ := by
  let k := (c + 8 - g%8)%8
  have hk : k ≤ g := by dsimp only [k]; omega
  obtain ⟨x, hx, hr⟩ := totals hs g k hk w
  have hm : (g+k)%8 = c := by dsimp only [k]; omega
  rw [hx (by omega), hm] at hr
  exact hr

-- Split the code into a 32-bit word and the low three bits.
abbrev Packed := Fin 34359738368

def restore (x : Packed) : Register :=
  ⟨⟨x.val / 8, by omega⟩, x.val % 8⟩

def pack (w : Word) (c : Nat) (hc : c < 8) : Packed :=
  ⟨8 * w.val + c, by omega⟩

theorem sufficient (w : Word) (c : Nat) (hc : c < 8) :
    restore (pack w c hc) = ⟨w, c⟩ := by
  have q : (8*w.val+c)/8 = w.val := by omega
  have r : (8*w.val+c)%8 = c := by omega
  simp [restore, pack, q, r]

theorem necessary {Code : Type} (hs : Steerable mix) (ho : Observable mix)
    (g : Nat) (hg : 7 ≤ g) (send : Register → Code) (reply : Code → Nat × Word)
    (correct : ∀ s, Reach mix g s → reply (send s) = (s.cursor, mix g s.stream 0))
    (x y : Packed) (same : send (restore x) = send (restore y)) : x = y := by
  have all (i : Packed) : Reach mix g (restore i) :=
    reachable hs g hg (restore i).stream (i.val % 8) (by omega)
  have eq := congrArg reply same
  rw [correct _ (all x), correct _ (all y)] at eq
  have hc : x.val % 8 = y.val % 8 := congrArg Prod.fst eq
  have hw : (restore x).stream = (restore y).stream := ho g _ _ (congrArg Prod.snd eq)
  have hq : x.val / 8 = y.val / 8 := congrArg Fin.val hw
  exact Fin.ext (by omega)


-- Deleting the first input permits deletion of its image.
private theorem size {n m : Nat} (f : Fin n → Fin m)
    (inj : ∀ i j, f i = f j → i = j) : n ≤ m := by
  induction n generalizing m with
  | zero => exact Nat.zero_le m
  | succ n ih =>
    cases m with
    | zero => exact Fin.elim0 (f 0)
    | succ m =>
      have avoid (i : Fin n) : (f i.succ).val ≠ (f 0).val :=
        fun eq => i.succ_ne_zero (inj i.succ 0 (Fin.ext eq))
      let shrink (i : Fin n) : Fin m :=
        ⟨if (f i.succ).val < (f 0).val then (f i.succ).val else (f i.succ).val - 1, by
         have := avoid i
         split <;> omega⟩
      apply Nat.succ_le_succ
      apply ih shrink
      intro i j eq
      apply Fin.succ_inj.mp
      apply inj
      apply Fin.ext
      have hi := avoid i
      have hj := avoid j
      have h := congrArg Fin.val eq
      simp only [shrink] at h
      split at h <;> split at h <;> omega

theorem lower_bound {n : Nat} (hs : Steerable mix) (ho : Observable mix)
    (g : Nat) (hg : 7 ≤ g) (send : Register → Fin n) (reply : Fin n → Nat × Word)
    (correct : ∀ s, Reach mix g s → reply (send s) = (s.cursor, mix g s.stream 0)) :
    34359738368 ≤ n :=
  size (fun i : Packed => send (restore i)) (necessary hs ho g hg send reply correct)

#print axioms sufficient
#print axioms lower_bound

end PrivateChannel
