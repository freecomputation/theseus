//! Experiment 30. A bounded bit stream after the two checkpoint words.
use super::*;
use residual::PRIOR;

const START: u32 = PRIOR + 8;
// Tight builds receive only a whole-byte allocation, never a width schedule.
const LIMIT: u32 = if cfg!(limited) {
    31
} else if cfg!(fit) {
    344 * 8
} else if cfg!(edge) {
    205 * 8
} else if cfg!(span) {
    204 * 8
} else {
    400 * 8
};
const BYTES: u32 = LIMIT.div_ceil(8);
const VALID: u32 = 1 << 31;
const COMMAND: u32 = 1 << 30;

pub fn init() {
    store(PRIOR, 0);
    // One guard word immediately follows the allocation, even if unaligned.
    for i in 0..BYTES + 4 {
        unsafe {
            write((START + i) as *mut u8, 0xa5);
        }
    }
}

pub fn offset() -> u32 {
    (load(PRIOR) >> 10) & 0xfff
}

pub fn append(packed: u32, width: u32) -> bool {
    let start = offset();
    if !(1..=32).contains(&width) || start + width > LIMIT {
        return false;
    }
    for i in 0..width {
        let pos = start + i;
        let addr = (START + pos / 8) as *mut u8;
        let mask = 1u8 << (pos % 8);
        let bit = if packed >> i & 1 == 0 { 0 } else { mask };
        unsafe {
            write(addr, (read(addr) & !mask) | bit);
        }
    }
    true
}

pub fn publish(cmd: u32) {
    store(PRIOR, load(PRIOR) | VALID | (cmd * COMMAND));
}

pub fn inspect() -> Option<u32> {
    // The observer always returns the same nibble. It supplies no length.
    say("sealed\n");
    assert_eq!(input(1), 11);
    let head = load(PRIOR);
    if head & VALID == 0 || head & 0x3fc00000 != 0 {
        return None;
    }
    Some((head & COMMAND) >> 30)
}

pub fn extract(y: u32) -> Option<u32> {
    let width = 32 - (y & 0x7fffffff).count_ones();
    let start = offset();
    if start + width > LIMIT {
        return None;
    }
    let mut packed = 0;
    for i in 0..width {
        let pos = start + i;
        let byte = unsafe { read((START + pos / 8) as *const u8) };
        packed |= ((byte as u32 >> (pos % 8)) & 1) << i;
    }
    Some(packed)
}
