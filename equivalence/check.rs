//! Arithmetic checks of the shared Rust transitions and transfer contract.
//! No guest, disk image, generated source or crates needed.
#![forbid(unsafe_code)]

mod model;

use std::collections::{BTreeSet, VecDeque};

type Body = [u32; 9];
type Sector = [u8; 512];
type Disk = [Sector; 8];
const LAST: u32 = 101;
const WORDS: [u32; 6] = [0, 1, u32::MAX, 0x8000_0000, 0x55aa_aa55, 0x0001_0203];

// A logical transport, independent of any padding/metadata in a guest.
fn send(s: Body, raw: usize) -> [u8; 37] {
    let mut bytes = [0; 37];
    for (field, value) in bytes.chunks_exact_mut(4).zip(s) {
        field.copy_from_slice(&value.to_le_bytes());
    }
    bytes[36] = (raw / 2) as u8;
    bytes
}

fn receive(bytes: &[u8]) -> Option<(Body, usize)> {
    if bytes.len() != 37 || bytes[36] >= 8 {
        return None;
    }
    let mut s = [0; 9];
    for (word, field) in s.iter_mut().zip(bytes.chunks_exact(4)) {
        *word = u32::from_le_bytes(field.try_into().ok()?);
    }
    Some((s, 2 * usize::from(bytes[36])))
}

// Count all complete CCM loop bodies and account for the final partial one.
// No execution of instructions and no calls to the guest scheduler.
fn expected(g: u32, stream: u32) -> Body {
    assert!(g <= LAST);
    if g == 0 {
        return [0, 0, 0, 0, 0, 0, 0, 0, stream];
    }
    let t = (40 * g).min(4003);
    let n = t.min(4002) - 2;
    let (full, phase) = (n / 4, n % 4);
    let terms = |p| full + u32::from(phase >= p);
    let sum = |k| k * (2001 - k) / 2;
    let fold = (1..=terms(2)).map(sum).fold(0, |a, b| a ^ b);
    [
        g,
        t,
        if full == 1000 { 6 } else { 2 + phase },
        u32::from(t == 4003),
        1000 - terms(3),
        1,
        sum(terms(1)),
        fold,
        stream,
    ]
}

// Compute a cyclic shift via two concatenated copies and a right shift.
fn rotate(w: u32, n: u32) -> u32 {
    let pair = u64::from(w) * 0x1_0000_0001;
    (pair >> (32 - n % 32)) as u32
}

fn mix(g: u32, old: u32, input: u32) -> u32 {
    rotate(old, 5) ^ (u64::from(input) + u64::from(g)) as u32
}

// Enumerate the exact finite control projection. Payload words are tested
// separately. Generations, both orders, both commands and raw flags are exact.
fn closure() {
    let mut todo = VecDeque::from([(0u32, 0usize, 0usize, false)]);
    let mut seen = BTreeSet::new();
    let mut cursors = [0u8; 102];
    let (mut swaps, mut feeds, mut checks) = (0, 0, 0);
    while let Some(key @ (g, cursor, raw, reverse)) = todo.pop_front() {
        if !seen.insert(key) {
            continue;
        }
        assert!(raw < 16 && raw / 2 == cursor);
        cursors[g as usize] |= 1 << cursor;
        let (copy, restored) = receive(&send(expected(g, !g), raw)).unwrap();
        assert_eq!(copy, expected(g, !g));
        assert_eq!(restored, cursor * 2);
        for order in [false, true] {
            todo.push_back((g, cursor, restored, order));
            swaps += 1;
        }
        if g == LAST {
            continue;
        }
        for cmd in 0..2 {
            let (next, first) = model::advance(raw, cmd);
            assert_eq!((first, next & 1), (cursor, cmd));
            let ideal = (cursor + [1, 2][cmd]) & 7;
            todo.push_back((g + 1, ideal, next, reverse));
            feeds += 1;
        }
        for old in WORDS {
            for input in WORDS {
                let mut s = expected(g, old);
                model::dispatch(&mut s, input, reverse);
                assert_eq!(s, expected(g + 1, mix(g, old, input)));
                checks += 1;
            }
        }
    }
    for (g, mask) in cursors.iter().enumerate() {
        assert_eq!(mask.count_ones(), (g as u32 + 1).min(8));
    }
    for raw in 0..16 {
        for cmd in 0..2 {
            assert_eq!(model::advance(raw, cmd), model::advance(raw ^ 1, cmd));
        }
    }
    println!("closure: {} control states, {swaps} transfers, {feeds} request edges, {checks} dispatch checks", seen.len());
    println!("terminal: {:?}", &expected(LAST, 0)[..8]);
}

// Each witness is a complete path from the reset state. At the transfer
// cut the new owner must reconstruct the pair before seeing another input.
fn witness(g: u32, code: u64) -> (u32, usize) {
    let (target, cursor) = ((code >> 3) as u32, (code & 7) as usize);
    let extra = (cursor + 8 - (g as usize & 7)) % 8;
    let (mut body, mut raw) = (model::START, 0);
    for round in 0..g {
        let cmd = usize::from((round as usize) < extra);
        let input = if round + 1 == g {
            (target ^ rotate(body[8], 5)).wrapping_sub(round)
        } else {
            0
        };
        model::dispatch(&mut body, input, false);
        raw = model::advance(raw, cmd).0;
    }
    let (copy, restored) = receive(&send(body, raw)).unwrap();
    assert_eq!(copy, expected(g, target));
    assert_eq!(restored, 2 * cursor);
    (copy[8], restored / 2)
}

fn private_channel() {
    let mut detected = 0;
    for g in 7..LAST {
        let zero = witness(g, 0);
        for bit in 0..35 {
            let mask = 1 << bit;
            let drop_bit = |x: u64| x & !mask;
            assert_eq!(drop_bit(mask), drop_bit(0));
            assert_ne!(witness(g, mask), zero);
            detected += 1;
        }
    }
    println!("private channel: {detected} single-bit omission witnesses at generations 7..100");
}

// Enumerate all generation/sector slots, check a representative set of
// complete private words per slot, and verify that the rank has no gaps.
fn dense() {
    let mut slots = BTreeSet::new();
    let mut checked = 0;
    for g in 1..LAST {
        let start: u32 = (1..g).map(|prior| (prior + 1).min(8)).sum();
        for cursor in 0..8u32 {
            let k = (cursor + 8 - g % 8) % 8;
            if k > g {
                continue;
            }
            let rank = start + k;
            assert!(slots.insert(rank));
            for word in WORDS {
                let number = (u64::from(rank) << 32) | u64::from(word);
                assert!(number < (1 << 42));
                let mut j = (number >> 32) as u32;
                let mut decoded = 1u32;
                while j > decoded.min(7) {
                    j -= (decoded + 1).min(8);
                    decoded += 1;
                }
                let got = ((decoded + j) % 8) as usize;
                let code = (u64::from(word) << 3) | u64::from(cursor);
                assert_eq!(decoded, g);
                assert_eq!(witness(g, code), (number as u32, got));
                checked += 1;
            }
        }
    }
    assert!(slots.into_iter().eq(0..779));
    let count = 779u64 << 32;
    assert!((1 << 41) < count && count <= (1 << 42));
    println!("dense code: 779 consecutive slots, {count} reports, {checked} witness paths");
}

fn sector(s: Body, request: u32, index: usize) -> Sector {
    let seed = s[0].wrapping_mul(0x0101_0101)
        ^ s[6]
        ^ s[8]
        ^ request
        ^ (index as u32).wrapping_mul(0x9e37_79b9);
    let mut result = [0; 512];
    for (i, word) in result.chunks_exact_mut(4).enumerate() {
        let value = seed.rotate_left((i & 31) as u32) ^ i as u32;
        word.copy_from_slice(&value.to_le_bytes());
    }
    result
}

// Independent disk oracle, generating individual bytes rather than words.
fn predicted_byte(s: Body, request: u32, index: usize, byte: usize) -> u8 {
    let seed = (u64::from(s[0]) * 16843009
        ^ u64::from(s[6] ^ s[8] ^ request)
        ^ (index as u64 * 2654435769)) as u32;
    let i = (byte / 4) as u32;
    ((rotate(seed, i) ^ i) >> (8 * (byte % 4))) as u8
}

fn traces() {
    let (mut transfers, mut reports, mut blocks) = (0, 0, 0);
    for scenario in 0..16 {
        let (mut s, mut raw, mut reverse) = (model::START, 0, false);
        let (mut current, mut cursor, mut random) = (0, 0, 29u32);
        let mut disk: Disk = [[0xa5; 512]; 8];
        let mut ideal = disk;
        for g in 0..LAST {
            let switches = match scenario / 4 {
                0 => 0,
                1 => u32::from(g != 0), // 100 changes
                2 => 3 * u32::from(g % 7 == 0),
                _ => (random >> 30) & 3,
            };
            for _ in 0..switches {
                (s, raw) = receive(&send(s, raw)).unwrap();
                reverse = !reverse;
                transfers += 1;
            }
            // Pre-dispatch observation, before request or disk access.
            assert_eq!((s[8], raw / 2), (current, cursor));
            random = random.wrapping_mul(1664525).wrapping_add(1013904223);
            let (request, cmd) = match scenario % 4 {
                0 => (0, 0),
                1 => (u32::MAX, 1),
                2 => (WORDS[g as usize % WORDS.len()], (g & 1) as usize),
                _ => (random, ((random >> 16) & 1) as usize),
            };
            model::dispatch(&mut s, request, reverse);
            let (next, first) = model::advance(raw, cmd);
            assert_eq!(first, cursor);
            current = mix(g, current, request);
            let expected_body = expected(g + 1, current);
            assert_eq!(s, expected_body);
            for offset in 0..=cmd {
                let index = (first + offset) % 8;
                disk[index] = sector(s, request, index);
                for (byte, value) in ideal[cursor].iter_mut().enumerate() {
                    *value = predicted_byte(expected_body, request, cursor, byte);
                }
                assert_eq!(disk[index], ideal[cursor]);
                cursor = (cursor + 1) & 7;
                blocks += 1;
            }
            raw = next;
            assert_eq!((raw / 2, disk), (cursor, ideal));
            reports += 1;
        }
    }
    println!("traces: 16 runs, {transfers} transfers, {reports} full prefix comparisons, {blocks} sector readbacks");
}

fn controls() {
    let mut body = model::START;
    model::dispatch(&mut body, 0x0102_0304, true);
    let (raw, first) = model::advance(0, 1);
    let mut msg = send(body, raw);
    assert_eq!(&msg[32..36], &[4, 3, 2, 1]);
    assert!(receive(&msg[..36]).is_none());
    assert!(receive(&[0; 38]).is_none());
    for tag in 8..=u8::MAX {
        msg[36] = tag;
        assert!(receive(&msg).is_none());
    }

    // A structurally valid but semantically wrong transfer can escape
    // parsing. Both mutations must be visible to the next observer.
    msg[36] = 0;
    let (bad, reset) = receive(&msg).unwrap();
    assert_ne!((bad[8], reset / 2), (body[8], raw / 2));
    msg = send(body, raw);
    msg[32..36].fill(0);
    let (lost, recovered) = receive(&msg).unwrap();
    assert_ne!((lost[8], recovered / 2), (body[8], raw / 2));
    let mut double = body;
    model::dispatch(&mut double, 0x0102_0304, false);
    assert_ne!(double, expected(1, 0x0102_0304));
    let mut stale = sector(body, 0x0102_0304, first);
    stale[511] ^= 1;
    assert_ne!(stale[511], predicted_byte(body, 0x0102_0304, first, 511));

    // Equal logical states do not justify exposing the last raw bit.
    let (_, canonical) = receive(&send(body, raw)).unwrap();
    assert_ne!(canonical, raw);
    assert_eq!(model::advance(raw, 1), model::advance(canonical, 1));
    println!("controls: bad lengths and 248 invalid tags rejected, cursor reset, word loss, double dispatch, readback flip and raw leakage observed");
}

fn main() {
    closure();
    private_channel();
    dense();
    traces();
    controls();
}
