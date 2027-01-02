// Serial profile for the exchange kernel. No external step number on import.
use super::*;

const FULL: u32 = 0;
const LOW: u32 = 1;
const FOLD: u32 = 2;
const PARITY: u32 = 3;
const STOP: u32 = 4;
const MATCH: u32 = 5;

fn depth(p: u32, g: u32) -> u32 {
    (COUNT - g).min(match p { LOW => 32, FOLD => 16, PARITY => 1, _ => 0 })
}

fn size(p: u32, g: u32) -> u64 {
    match p {
        FULL | MATCH => ((g+1).min(8) as u64) << 32,
        _ => 1u64 << depth(p, g),
    }
}

fn pack(p: u32, g: u32, c: u32, s: u32) -> u64 {
    let mut base = 0;
    for k in 1..g { base += size(p,k); }
    let mut local = 0;
    match p {
        FULL | MATCH => local = ((c.wrapping_sub(g) & 7) as u64) << 32 | s as u64,
        PARITY => local = (s.count_ones() & 1) as u64,
        _ => {
            let pairs = if p == FOLD { s ^ s.rotate_left(16) } else { s };
            for j in 0..depth(p,g) {
                let bit = (pairs >> ((27*(j+1))&31)) & 1;
                local |= (bit as u64) << j;
            }
        }
    }
    base + local
}

fn install(p: u32, mut code: u64) -> bool {
    for g in 1..COUNT {
        let n = size(p,g);
        if code >= n {
            code -= n;
            continue;
        }
        let mut c = g & 7;
        let mut s = 0;
        match p {
            FULL | MATCH => { c = (g + (code >> 32) as u32) & 7; s = code as u32; }
            PARITY => s = code as u32,
            _ => {
                // For fold, use only one member of each opposite pair.
                for j in 0..depth(p,g) {
                    s |= (((code >> j) & 1) as u32).rotate_right(5*(j+1));
                }
            }
        }
        persist(&restore(g,s), (2*c) as usize);
        return true;
    }
    false
}

fn reply(p: u32, state: &[u32; 9], c: u32) {
    let s = state[8];
    say("R");
    if p == FULL {
        for &v in state { field(v); }
        field(c);
    } else {
        field(state[3]);
        if p != STOP {
            field(match p {
                LOW => s & 1,
                FOLD => (s ^ (s >> 16)) & 1,
                PARITY => s.count_ones() & 1,
                MATCH => (s == (1u32 << c)) as u32,
                _ => unreachable!(),
            });
        }
    }
    byte(10);
}

pub fn run() -> ! {
    let mut active = None;
    say("THESEUS\n");
    loop {
        let op = input(1);
        match op {
            0 | 1 => {
                let p = input(1);
                let code = if op == 1 {
                    let high = input(8);
                    ((high as u64) << 32) | input(8) as u64
                } else { 0 };
                if p <= MATCH && (op == 0 || install(p,code)) {
                    if op == 0 { persist(&model::START, 0); }
                    active = Some(p);
                    say("OK\n");
                    continue;
                }
            }
            2 => {
                let word = input(8);
                let b = input(1);
                if let Some(p) = active {
                    if b < 2 {
                        let mut state = snapshot(LIVE);
                        model::dispatch(&mut state, word, false);
                        let (raw,_) = model::advance(load(LIVE+36) as usize, b as usize);
                        if state[0] == COUNT {
                            active = None;
                            wipe(LIVE,40);
                        } else { persist(&state,raw); }
                        reply(p,&state,(raw/2) as u32);
                        continue;
                    }
                }
            }
            3 => {
                if let Some(p) = active.take() {
                    let g = load(LIVE);
                    if (1..COUNT).contains(&g) {
                        let rank = pack(p,g,load(LIVE+36)/2,load(LIVE+32));
                        wipe(LIVE,40);
                        say("K");
                        field((rank>>32) as u32);
                        field(rank as u32);
                        byte(10);
                        continue;
                    }
                }
            }
            _ => {}
        }
        active = None;
        wipe(LIVE,40);
        say("INVALID\n");
    }
}
