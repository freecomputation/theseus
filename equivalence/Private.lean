import Lean

/- Independent lower bound for *private* transfer at a known generation.
   The successor can use only the transferred code to reconstruct the
   pre-dispatch pair (stream word, first sector). -/
namespace PrivateChannel

abbrev Word := Fin 4294967296

structure Register where
  stream : Word
  cursor : Nat

abbrev Mix := Nat → Word → Word → Word

-- Inputs can set the next stream word arbitrarily from each old word.
def Steerable (mix : Mix) : Prop :=
  ∀ (g : Nat) (old target : Word), ∃ input, mix g old input = target


-- Rotate the low 27 bits up by five positions and move the other five
-- to the bottom. The choice of input in 'steer' undoes both XOR and +g.
def rotate (old : Word) : Nat :=
  32 * (old.val % 134217728) + old.val / 134217728

private theorem xor_bound (a b : Nat) (ha : a < 4294967296) (hb : b < 4294967296) :
    a ^^^ b < 4294967296 :=
  Nat.xor_lt_two_pow (n := 32) ha hb

def rolling : Mix := fun g old i =>
  ⟨rotate old ^^^ ((i.val + g) % 4294967296), by
    apply xor_bound
    · unfold rotate; omega
    · omega⟩

private theorem cancel (a b : Nat) : a ^^^ (a ^^^ b) = b := by
  apply Nat.eq_of_testBit_eq
  intro i
  rw [Nat.testBit_xor, Nat.testBit_xor]
  cases a.testBit i <;> cases b.testBit i <;> rfl

theorem steer : Steerable rolling := by
  intro g old target
  let t := rotate old ^^^ target.val
  have ht : t < 4294967296 := xor_bound _ _ (by unfold rotate; omega) target.isLt
  let i : Word := ⟨(t + 4294967296 - g % 4294967296) % 4294967296, by omega⟩
  have hi : (i.val + g) % 4294967296 = t := by dsimp only [i]; omega
  refine ⟨i, Fin.ext ?_⟩
  change rotate old ^^^ ((i.val + g) % 4294967296) = target.val
  rw [hi]
  exact cancel _ _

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

theorem necessary {Code : Type} (hs : Steerable mix)
    (g : Nat) (hg : 7 ≤ g) (send : Register → Code) (reply : Code → Word × Nat)
    (correct : ∀ s, Reach mix g s → reply (send s) = (s.stream, s.cursor))
    (x y : Packed) (same : send (restore x) = send (restore y)) : x = y := by
  have all (i : Packed) : Reach mix g (restore i) :=
    reachable hs g hg (restore i).stream (i.val % 8) (by omega)
  have eq := congrArg reply same
  rw [correct _ (all x), correct _ (all y)] at eq
  have hc : x.val % 8 = y.val % 8 := congrArg Prod.snd eq
  have hw : (restore x).stream = (restore y).stream := congrArg Prod.fst eq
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

theorem lower_bound {n : Nat} (hs : Steerable mix)
    (g : Nat) (hg : 7 ≤ g) (send : Register → Fin n) (reply : Fin n → Word × Nat)
    (correct : ∀ s, Reach mix g s → reply (send s) = (s.stream, s.cursor)) :
    34359738368 ≤ n :=
  size (fun i : Packed => send (restore i)) (necessary hs g hg send reply correct)


/- Include the generation in the observable tuple. For live cuts 1 through
   100, use 2,3,...,7 slots for generations 1..6 and 8 thereafter. -/

abbrev Report := Nat × Word × Nat
abbrev Dense := Fin 3345779523584

def start (g : Nat) : Nat :=
  if g = 1 then 0 else if g = 2 then 2 else if g = 3 then 5 else
  if g = 4 then 9 else if g = 5 then 14 else if g = 6 then 20 else
  27 + 8 * (g - 7)

def generation (j : Nat) : Nat :=
  if j < 2 then 1 else if j < 5 then 2 else if j < 9 then 3 else
  if j < 14 then 4 else if j < 20 then 5 else if j < 27 then 6 else
  7 + (j - 27) / 8

def number (r : Report) : Nat :=
  (start r.1 + ((r.2.2 + 8 - r.1 % 8) % 8)) * 4294967296 + r.2.1.val

def recover (x : Nat) : Report :=
  let j := x / 4294967296
  let g := generation j
  (g, ⟨x % 4294967296, by omega⟩, (g + (j - start g)) % 8)

private theorem late (g : Nat) (h : 7 ≤ g) :
    start g = 27 + 8 * (g - 7) := by
  unfold start
  (repeat' split) <;> omega

private theorem position (g k : Nat) (h : 1 ≤ g) (e : g ≤ 100)
    (hk : k ≤ g) (hs : k < 8) :
    start g + k < 779 ∧ generation (start g + k) = g := by
  by_cases h1 : g = 1
  · subst g; simp [start]; unfold generation; (repeat' split) <;> omega
  by_cases h2 : g = 2
  · subst g; simp [start]; unfold generation; (repeat' split) <;> omega
  by_cases h3 : g = 3
  · subst g; simp [start]; unfold generation; (repeat' split) <;> omega
  by_cases h4 : g = 4
  · subst g; simp [start]; unfold generation; (repeat' split) <;> omega
  by_cases h5 : g = 5
  · subst g; simp [start]; unfold generation; (repeat' split) <;> omega
  by_cases h6 : g = 6
  · subst g; simp [start]; unfold generation; (repeat' split) <;> omega
  rw [late g (by omega)]
  unfold generation
  (repeat' split) <;> omega

private theorem cover (j : Nat) (hj : j < 779) :
    ∃ g k : Nat, 1 ≤ g ∧ g ≤ 100 ∧ k ≤ g ∧ k < 8 ∧ start g + k = j := by
  by_cases h1 : j < 2
  · exact ⟨1, j, by simp [start]; omega⟩
  by_cases h2 : j < 5
  · exact ⟨2, j - 2, by simp [start]; omega⟩
  by_cases h3 : j < 9
  · exact ⟨3, j - 5, by simp [start]; omega⟩
  by_cases h4 : j < 14
  · exact ⟨4, j - 9, by simp [start]; omega⟩
  by_cases h5 : j < 20
  · exact ⟨5, j - 14, by simp [start]; omega⟩
  by_cases h6 : j < 27
  · exact ⟨6, j - 20, by simp [start]; omega⟩
  exact ⟨7 + (j-27)/8, (j-27)%8, by rw [late _ (by omega)]; omega⟩

private theorem remainder {g : Nat} {s : Register} (hr : Reach mix g s) :
    ∃ k : Nat, k ≤ g ∧ k < 8 ∧ s.cursor = (g+k)%8 := by
  induction hr with
  | start => exact ⟨0, by decide⟩
  | @step g w c _prior i extra h ih =>
    obtain ⟨k, a, b, hc⟩ := ih
    change c = (g+k)%8 at hc
    refine ⟨(k + extra)%8, ?_, ?_, ?_⟩
    · omega
    · omega
    · change (c + 1 + extra) % 8 = (g+1+(k+extra)%8)%8
      omega

private theorem rank (g k : Nat) (w : Word) (hk : k < 8) :
    number (g, w, (g+k)%8) = (start g + k)*4294967296 + w.val := by
  have h : ((g+k)%8 + 8 - g%8)%8 = k := by omega
  simp [number, h]

theorem dense_upper (g : Nat) (h : 1 ≤ g) (e : g ≤ 100)
    (s : Register) (hr : Reach mix g s) :
    number (g, s.stream, s.cursor) < 3345779523584 ∧
    recover (number (g, s.stream, s.cursor)) = (g, s.stream, s.cursor) := by
  obtain ⟨k, a, b, hc⟩ := remainder hr
  obtain ⟨bound, hg⟩ := position g k h e a b
  rw [hc, rank g k s.stream b]
  let x := (start g + k)*4294967296 + s.stream.val
  have word : x % 4294967296 = s.stream.val := by dsimp only [x]; omega
  have slot : x / 4294967296 = start g + k := by dsimp only [x]; omega
  constructor
  · omega
  · change recover x = _
    simp [recover, slot, hg, word]
    omega

-- The encoder can use arbitrary additional history. For each reachable
-- report it suffices that *some* code elicits it from the same decoder.
theorem dense_lower {n : Nat} (hs : Steerable mix) (reply : Fin n → Report)
    (correct : ∀ g, 1 ≤ g → g ≤ 100 → ∀ s, Reach mix g s →
      ∃ z, reply z = (g, s.stream, s.cursor)) :
    3345779523584 ≤ n := by
  have all (x : Dense) : ∃ z, number (reply z) = x.val := by
    obtain ⟨g, k, h, e, a, b, j⟩ := cover (x.val / 4294967296) (by omega)
    let w : Word := ⟨x.val % 4294967296, by omega⟩
    obtain ⟨v, hv, hr⟩ := totals hs g k a w
    obtain ⟨z, hz⟩ := correct g h e _ hr
    refine ⟨z, ?_⟩
    rw [hz]
    change number (g, v, (g+k)%8) = x.val
    rw [rank g k v b, hv (by omega), j]
    have hw : w.val = x.val % 4294967296 := rfl
    omega
  apply size (fun x => Classical.choose (all x))
  intro x y eq
  apply Fin.ext
  exact (Classical.choose_spec (all x)).symm.trans
    ((congrArg (fun z => number (reply z)) eq).trans (Classical.choose_spec (all y)))

theorem bits : 2^41 < (3345779523584 : Nat) ∧ (3345779523584 : Nat) ≤ 2^42 := by decide


-- Exact capacity with the concrete rolling task and no externally supplied
-- generation. A decoder may use any code for each reachable report.
def supports (n : Nat) : Prop :=
  ∃ reply : Fin n → Report, ∀ g, 1 ≤ g → g ≤ 100 → ∀ s, Reach rolling g s →
    ∃ z, reply z = (g, s.stream, s.cursor)

theorem capacity (n : Nat) : supports n ↔ 3345779523584 ≤ n := by
  constructor
  · intro witness
    obtain ⟨reply, h⟩ := witness
    exact dense_lower steer reply h
  · intro hn
    refine ⟨fun z => recover z.val, ?_⟩
    intro g h e s hr
    obtain ⟨lt, eq⟩ := dense_upper g h e s hr
    exact ⟨⟨number (g, s.stream, s.cursor), Nat.lt_of_lt_of_le lt hn⟩, eq⟩

theorem fixed_width : ¬ supports (2^41) ∧ supports (2^42) := by
  rw [capacity, capacity]
  decide

#print axioms capacity
#print axioms fixed_width
#print axioms steer
#print axioms dense_upper
#print axioms dense_lower
#print axioms bits

#print axioms sufficient
#print axioms lower_bound

end PrivateChannel
