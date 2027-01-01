//! Two-processor Theseus fixture. No OS services or runtime below the gate.
#![no_std]
#![no_main]

mod owner;

use core::arch::{asm, global_asm, x86::__cpuid};
use core::sync::atomic::{AtomicU32 as Word, Ordering::SeqCst};
use owner::{Cpu, Gate, Result as Claim, Ticket};

// Both paths in the existing startup code jump with 16-byte-aligned
// separate stacks. Enable SSE for the i686 Rust ABI before the first call.
global_asm!(
    r#"
    .section .entry,"ax"
    .global repeat_entry
repeat_entry:
    mov eax, cr0
    and eax, -13
    or eax, 2
    mov cr0, eax
    mov eax, cr4
    or eax, 0x600
    mov cr4, eax
    call repeat_main
    ud2
"#
);

fn print(s: &str) {
    for c in s.bytes() {
        // QEMU debugcon, with no shared UART state.
        unsafe {
            asm!("out 0xe9, al", in("al") c, options(nostack, nomem));
        }
    }
}

fn digits(n: u32) {
    if n >= 10 {
        digits(n / 10);
    }
    let c = b'0' + (n % 10) as u8;
    unsafe {
        asm!("out 0xe9, al", in("al") c, options(nostack, nomem));
    }
}

fn field(n: u32) {
    print(" ");
    digits(n);
}

fn exit(code: u32) -> ! {
    unsafe {
        asm!("out dx, eax", in("dx") 0xf4u16, in("eax") code, options(nostack));
    }
    loop {
        core::hint::spin_loop();
    }
}

// Prebuilt i686 core retains this reference even for panic=abort.
// No unwinder exists here. Treat any attempt to use one as a failed trial.
#[no_mangle]
pub extern "C" fn rust_eh_personality() -> ! {
    exit(2)
}

#[panic_handler]
fn failure(_: &core::panic::PanicInfo) -> ! {
    print("FAIL\n");
    exit(1)
}

const ROUNDS: u32 = 100;
static INITIAL: (Gate, Ticket) = Gate::start();
static MAIL: Word = Word::new(u32::MAX);
static READY: [Word; 2] = [Word::new(0), Word::new(0)];
static AP_ONLINE: Word = Word::new(0);
static AP_DONE: Word = Word::new(0);
static DENIALS: Word = Word::new(0);
static OUTCOMES: [Word; 2] = [Word::new(0), Word::new(0)];

// The only active computation. Keep each cell safe to share, and use the
// ownership gate (never a payload lock) to authorize the complete update.
static STEPS: Word = Word::new(0);
static PC: Word = Word::new(0);
static HALTED: Word = Word::new(0);
static R: [Word; 4] = [const { Word::new(0) }; 4];

fn state() {
    field(STEPS.load(SeqCst));
    field(PC.load(SeqCst));
    field(HALTED.load(SeqCst));
    for r in &R {
        field(r.load(SeqCst));
    }
    print("\n");
}

// Specialize the seven instructions of the CCM sum fixture. Its values
// fit in 32 bits. This is not a general-purpose CCM interpreter.
fn advance(count: u32) {
    let mut pc = PC.load(SeqCst);
    let mut a = R[0].load(SeqCst);
    let mut b = R[1].load(SeqCst);
    let mut c = R[2].load(SeqCst);
    let mut d = R[3].load(SeqCst);
    for i in 0..count {
        assert_eq!(HALTED.load(SeqCst), 0);
        match pc {
            0 => a = 1000,
            1 => b = 1,
            2 => c += a,
            3 => d ^= c,
            4 => a -= b,
            5 if a != 0 => {
                pc = 2;
                continue;
            }
            5 => (),
            6 => {
                assert_eq!(i + 1, count);
                HALTED.store(1, SeqCst);
                break;
            }
            _ => panic!(),
        }
        pc += 1;
    }
    for (cell, value) in R.iter().zip([a, b, c, d]) {
        cell.store(value, SeqCst);
    }
    PC.store(pc, SeqCst);
    STEPS.fetch_add(count, SeqCst);
}

fn reject(t: Ticket, cpu: Cpu) {
    assert_eq!(INITIAL.0.run(t, cpu, || panic!()), Claim::Denied);
    DENIALS.fetch_add(1, SeqCst);
}

fn attempt(ticket: Ticket, cpu: Cpu, id: u32) -> bool {
    let g = ticket.generation();
    let result = INITIAL.0.run(ticket, cpu, || {
        assert_eq!(STEPS.load(SeqCst), 1554 + 24 * g + g.min(49));
        advance(if g < 49 { 25 } else { 24 });
        print("slice");
        field(g);
        field(id);
        state();
        g + 1 < ROUNDS
    });
    let next = match result {
        Claim::Next(t) => t.generation(),
        Claim::Done => ROUNDS,
        Claim::Denied => return false,
        Claim::Exhausted => panic!(),
    };
    assert_eq!(next, g + 1);
    OUTCOMES[id as usize].fetch_add(1, SeqCst);
    MAIL.store(next, SeqCst);
    true
}

fn wait(cell: &Word, want: u32) {
    while cell.load(SeqCst) < want {
        core::hint::spin_loop();
    }
}

#[no_mangle]
pub extern "C" fn repeat_main() -> ! {
    // The local APIC IDs of this exact two-vCPU QEMU topology are 0 and 1.
    #[allow(unused_unsafe)]
    let info = unsafe { __cpuid(1) };
    assert_eq!((info.ebx >> 16) & 255, 2);
    let id = info.ebx >> 24;
    assert!(id < 2);
    let cpu = if id == 0 { Cpu::Bsp } else { Cpu::Ap };
    if id == 0 {
        wait(&AP_ONLINE, 1);
        print("repeat ");
        print(env!("REPEAT_MODE"));
        print(" 0 1\n");
        for _ in 0..2 {
            advance(777);
            print("seed");
            state();
        }
        MAIL.store(INITIAL.1.generation(), SeqCst);
    } else {
        AP_ONLINE.store(1, SeqCst);
        while MAIL.load(SeqCst) == u32::MAX {
            core::hint::spin_loop();
        }
    }

    if id == 1 && cfg!(missing) {
        AP_DONE.store(1, SeqCst);
        loop {
            core::hint::spin_loop();
        }
    }

    for g in 0..ROUNDS {
        wait(&MAIL, g);
        let t = Ticket::delivered(MAIL.load(SeqCst));
        assert_eq!(t.generation(), g);
        if !cfg!(missing) {
            // Harness rendezvous. Neither contender can claim until both
            // have captured the same immutable invitation. No payload here.
            READY[id as usize].store(g + 1, SeqCst);
            wait(&READY[(1 - id) as usize], g + 1);
        }
        if cfg!(race) {
            let _ = attempt(t, cpu, id);
        } else if cfg!(delayed) && id == 1 && g % 2 == 0 {
            // Carry this AP claim over a complete BSP slice. The BSP
            // cannot start its next attempt until the next rendezvous.
            wait(&MAIL, g + 1);
            assert_eq!(MAIL.load(SeqCst), g + 1);
            reject(t, cpu);
            if g != 0 {
                reject(INITIAL.1, cpu);
            }
            print("late");
            field(g);
            field(g + 1);
            print("\n");
        } else if cfg!(missing)
            || (cfg!(alternate) && id == 1 - g % 2)
            || (cfg!(delayed) && id == g % 2)
        {
            assert!(attempt(t, cpu, id));
        }
        wait(&MAIL, g + 1);
    }
    if id == 1 {
        AP_DONE.store(1, SeqCst);
        loop {
            core::hint::spin_loop();
        }
    }
    wait(&AP_DONE, 1);
    reject(INITIAL.1, cpu);
    reject(Ticket::delivered(ROUNDS - 1), cpu);
    let a = OUTCOMES[0].load(SeqCst);
    let b = OUTCOMES[1].load(SeqCst);
    assert_eq!(a + b, ROUNDS);
    assert_eq!(STEPS.load(SeqCst), 4003);
    assert_eq!(HALTED.load(SeqCst), 1);
    assert_eq!(R[2].load(SeqCst), 500500);
    print("pass");
    field(a);
    field(b);
    field(DENIALS.load(SeqCst));
    state();
    exit(0x10)
}
