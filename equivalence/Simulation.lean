import Lean

/- Milestone 24. Every committed round is observable. A change of owner at
a completed boundary and rejection of an uncommitted candidate are silent.
No fairness or recovery after a partial external effect is assumed. -/
namespace Theseus

structure Request where
  word : Nat
  extra : Bool

structure Body (C W : Type) where
  generation : Nat
  task : C
  stream : W

structure Contract (C W D : Type) where
  ccm : Nat → C → C
  mix : Nat → W → Nat → W
  write : D → Body C W → Request → Nat → D

structure Visible (C W D : Type) where
  body : Body C W
  disk : D
  cursor : Nat

structure Physical (C W D : Type) where
  body : Body C W
  disk : D
  raw : Nat
  reverse : Bool

inductive Event where
  | replace (order : Bool)
  | reject
  | feed (i : Request)

variable {C W D : Type} (p : Contract C W D)

def runC (b : Body C W) : Body C W :=
  { b with task := p.ccm b.generation b.task }

def runW (b : Body C W) (i : Request) : Body C W :=
  { b with stream := p.mix b.generation b.stream i.word }

theorem commute (b : Body C W) (i : Request) :
    runC p (runW p b i) = runW p (runC p b) i := rfl

def finish (b : Body C W) : Body C W :=
  { b with generation := b.generation + 1 }

def flag (v : Bool) : Nat := if v then 1 else 0

theorem unpack (c : Nat) (v : Bool) : (2*c + flag v) / 2 = c := by
  cases v <;> simp [flag] <;> omega

-- The four octets of each u32 are serialized in least-significant-first order.
theorem octets (w : Nat) (h : w < 4294967296) :
    w % 256 + 256 * ((w / 256) % 256) +
    65536 * ((w / 65536) % 256) + 16777216 * ((w / 16777216) % 256) = w := by
  omega

def project (s : Physical C W D) : Visible C W D :=
  ⟨s.body, s.disk, s.raw / 2⟩

-- The representative drops the old command bit. The new owner may
-- arbitrarily select its own scheduling order for the next round.
def transfer (s : Physical C W D) (order : Bool) : Physical C W D :=
  { s with raw := 2 * (s.raw / 2), reverse := order }

theorem silent (s : Physical C W D) (order : Bool) :
    project (transfer s order) = project s := by
  have h := unpack (s.raw / 2) false
  change 2 * (s.raw / 2) / 2 = s.raw / 2 at h
  simp [transfer, project, h]

def ideal (s : Visible C W D) (i : Request) : Visible C W D :=
  let b := finish (runW p (runC p s.body) i)
  ⟨b, p.write s.disk b i s.cursor, (s.cursor + 1 + flag i.extra) % 8⟩

def concrete (s : Physical C W D) (i : Request) : Physical C W D :=
  let b := finish (if s.reverse then runC p (runW p s.body i) else runW p (runC p s.body) i)
  let first := s.raw / 2
  let next := (first + 1 + flag i.extra) % 8
  ⟨b, p.write s.disk b i first, 2 * next + flag i.extra, s.reverse⟩

theorem forward (s : Physical C W D) (i : Request) :
    project (concrete p s i) = ideal p (project s) i := by
  simp [concrete, project, ideal, unpack, commute]

-- Erasure leaves exactly the requests consumed by the uninterrupted run.
def erase : List Event → List Request
  | [] => []
  | .replace _ :: es => erase es
  | .reject :: es => erase es
  | .feed i :: es => i :: erase es

-- Return the pre-dispatch pair and complete logical state after *each*
-- step, together with the final state even for administrative-only scripts.
abbrev Transcript (C W D : Type) :=
  List (W × Nat × Visible C W D) × Visible C W D

def recordRound (old : W) (first : Nat) (s : Visible C W D) (r : Transcript C W D) :
    Transcript C W D :=
  ((old, first, s) :: r.1, r.2)

def uninterrupted (s : Visible C W D) : List Request → Transcript C W D
  | [] => ([], s)
  | i :: is =>
      let t := ideal p s i
      recordRound s.body.stream s.cursor t (uninterrupted t is)

def switching (s : Physical C W D) :
    List Event → Transcript C W D
  | [] => ([], project s)
  | .replace order :: es => switching (transfer s order) es
  | .reject :: es => switching s es
  | .feed i :: es =>
      let t := concrete p s i
      recordRound s.body.stream (s.raw / 2) (project t) (switching t es)

theorem equivalence (s : Physical C W D)
    (es : List Event) :
    switching p s es = uninterrupted p (project s) (erase es) := by
  induction es generalizing s with
  | nil => rfl
  | cons e es ih =>
    cases e with
    | replace order => simp only [switching, erase, ih, silent]
    | reject => simp only [switching, erase, ih]
    | feed i =>
      simp only [switching, erase, uninterrupted, ih, forward]
      rfl

#print axioms octets
#print axioms equivalence

end Theseus
