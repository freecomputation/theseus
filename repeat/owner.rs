//! Reusable single-boot ownership gate. A ticket is issued with a
//! publication. Never derive one from the value observed by a failed CAS.
#![forbid(unsafe_code)]

use core::sync::atomic::{AtomicU32, Ordering::SeqCst};

const LAST: u32 = u32::MAX >> 2;
const STOP: u32 = u32::MAX;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[repr(u32)]
pub enum Cpu {
    Ap = 1,
    Bsp = 2,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Ticket(u32);

impl Ticket {
    /// Decode an already issued, trusted mailbox message. A delayed
    /// worker must keep this instance, never reread the current mailbox.
    pub fn delivered(generation: u32) -> Self {
        Self(generation)
    }

    pub fn generation(self) -> u32 {
        self.0
    }
}

pub struct Gate(AtomicU32);

#[derive(Debug, PartialEq, Eq)]
pub enum Result {
    Denied,
    Next(Ticket),
    Done,
    Exhausted,
}

impl Gate {
    /// Construct once per boot. Tickets from different boots or gates
    /// must never mix. The caller binds each ticket to its own message.
    pub const fn start() -> (Self, Ticket) {
        (Self(AtomicU32::new(0)), Ticket(0))
    }

    /// The closure must finish all shared work before returning. Return
    /// true to publish another slice. A stalled winner blocks progress.
    pub fn run<F>(&self, ticket: Ticket, who: Cpu, work: F) -> Result
    where
        F: FnOnce() -> bool,
    {
        let generation = ticket.0;
        if generation > LAST {
            return Result::Denied;
        }
        let open = generation << 2;
        let owned = open | who as u32;
        if self.0.compare_exchange(open, owned, SeqCst, SeqCst).is_err() {
            return Result::Denied;
        }

        let (word, result) = if !work() {
            (STOP, Result::Done)
        } else if generation == LAST {
            (STOP, Result::Exhausted)
        } else {
            let next = generation + 1;
            (next << 2, Result::Next(Ticket(next)))
        };
        // Only this winner can reach publication. No payload accesses
        // by this owner after this operation. No timeout steals ownership.
        assert_eq!(self.0.compare_exchange(owned, word, SeqCst, SeqCst), Ok(owned));
        result
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn reject(gate: &Gate, ticket: Ticket) {
        let old = gate.0.load(SeqCst);
        for cpu in [Cpu::Ap, Cpu::Bsp] {
            assert_eq!(gate.run(ticket, cpu, || panic!("stale work")), Result::Denied);
            assert_eq!(gate.0.load(SeqCst), old);
        }
    }

    #[test]
    fn never_reopen_at_wrap() {
        let gate = Gate(AtomicU32::new((LAST - 1) << 2));
        let old = Ticket::delivered(LAST - 1);
        let last = Ticket(LAST);
        reject(&gate, last);
        assert_eq!(gate.run(old, Cpu::Bsp, || true), Result::Next(last));
        reject(&gate, old);
        assert_eq!(gate.run(last, Cpu::Bsp, || {
            reject(&gate, old);
            reject(&gate, last);
            true
        }), Result::Exhausted);
        assert_eq!(gate.0.load(SeqCst), STOP);
        for t in [old, last, Ticket(0), Ticket(LAST + 1), Ticket(u32::MAX)] {
            reject(&gate, t);
        }
    }

    #[test]
    fn no_takeover_after_claim() {
        let (gate, ticket) = Gate::start();
        let crash = std::panic::catch_unwind(|| {
            gate.run(ticket, Cpu::Ap, || panic!("interrupted winner"))
        });
        assert!(crash.is_err());
        reject(&gate, ticket);
        assert_eq!(gate.0.load(SeqCst), Cpu::Ap as u32);
    }

    #[test]
    fn one_winner_under_contention() {
        use std::sync::Barrier;
        let (gate, first) = Gate::start();
        let commits = AtomicU32::new(0);
        let mut ticket = first;
        let mut wins = [0, 0];
        for i in 0..100 {
            assert_eq!(ticket.generation(), i);
            if i > 0 {
                reject(&gate, first);
            }
            let barrier = Barrier::new(2);
            let claim = |cpu| {
                barrier.wait();
                gate.run(ticket, cpu, || {
                    assert_eq!(commits.fetch_add(1, SeqCst), i);
                    i < 99
                })
            };
            let (ap, bsp) = std::thread::scope(|s| {
                let handle = s.spawn(|| claim(Cpu::Ap));
                let other = claim(Cpu::Bsp);
                (handle.join().unwrap(), other)
            });
            let outcome = match (ap, bsp) {
                (Result::Denied, Result::Denied) => panic!("no winner"),
                (x, Result::Denied) => { wins[0] += 1; x }
                (Result::Denied, x) => { wins[1] += 1; x }
                _ => panic!("two winners"),
            };
            reject(&gate, ticket);
            if i < 99 {
                let Result::Next(next) = outcome else { panic!("missing next ticket") };
                ticket = next;
            } else {
                assert_eq!(outcome, Result::Done);
            }
        }
        assert_eq!(commits.load(SeqCst), 100);
        assert_eq!(gate.0.load(SeqCst), STOP);
        println!("100 races, AP wins {}, BSP wins {}, 100 commits", wins[0], wins[1]);
    }
}
