// Serial relay profile of the Theseus exchange kernel.
use super::*;

fn report(s: &[u32; 9], c: u32) {
    say("T");
    for x in s { field(*x); }
    field(c);
    let mut w = 0u64;
    if s[0] > 0 && s[0] < COUNT {
        for (i, b) in ready::guard_encode(s[0], c, s[8]).unwrap().iter().enumerate() {
            w |= (*b as u64) << (8*i);
        }
    }
    field((w >> 32) as u32);
    field(w as u32);
    byte(10)
}

pub fn run() -> ! {
    // A new owner starts empty. No work is accepted until installation.
    let mut active = false;
    say("THESEUS\n");
    loop {
        let op = input(1);
        if op == 0 {
            persist(&model::START, 0);
            active = true;
        } else if op == 1 {
            let mut buf = [0; 7];
            for b in &mut buf { *b = input(2) as u8; }
            if let Some((g,c,s,_)) = ready::guard_decode(buf,false) {
                persist(&restore(g,s), (2*c) as usize);
                active = true;
            } else {
                active = false;
                say("INVALID\n");
                continue;
            }
        } else if op == 2 {
            wipe(LIVE,4096);
            active = false;
            say("EMPTY\n");
            continue;
        } else {
            assert!(active);
            let request = input(8);
            let cmd = input(1);
            let mut s = snapshot(LIVE);
            model::dispatch(&mut s,request,false);
            let (raw,_) = model::advance(load(LIVE+36) as usize,cmd as usize);
            if op == 4 { s[8] ^= 1; } // false but legally encoded proposal
            persist(&s,raw);
            if op == 5 {
                // Lose the kernel during a proposal. No handoff routine runs.
                say("T 000");
                while get(0x3fd) & 0x40 == 0 {}
                let empty = [0u8;6];
                unsafe { asm!("lidt [{0:e}]", "ud2", in(reg) empty.as_ptr(), options(noreturn)) }
            }
        }
        report(&snapshot(LIVE),load(LIVE+36)/2);
    }
}
