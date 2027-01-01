//! Experiment 30. A bounded bit stream after the two checkpoint words.
use super::*;
use residual::PRIOR;

const START: u32 = PRIOR + 8;
// Tight builds receive only a whole-byte allocation, never a width schedule.
const LIMIT: u32 = if cfg!(limited) {
    31
} else if cfg!(recycle) {
    32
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

// Experiment 31. Only one handoff is outstanding. Use the low five bits
// of the cursor and retire the field before the next request.
const EMPTY: u32 = 0xa5a5a5a5;

pub fn retire(width: u32) {
    let next = offset() + width;
    if cfg!(recycle) {
        store(PRIOR, (next & 31) << 10);
        store(START, EMPTY);
    } else {
        store(PRIOR, next << 10);
    }
}

fn fits(start: u32, width: u32) -> bool {
    if cfg!(recycle) {
        start < LIMIT && width <= LIMIT
    } else {
        start + width <= LIMIT
    }
}

fn position(p: u32) -> u32 {
    if cfg!(recycle) {
        p & 31
    } else {
        p
    }
}

pub fn append(packed: u32, width: u32) -> bool {
    let start = offset();
    if cfg!(recycle) && (load(PRIOR) & VALID != 0 || load(START) != EMPTY) {
        return false;
    }
    if !(1..=32).contains(&width) || !fits(start, width) {
        return false;
    }
    for i in 0..width {
        let pos = position(start + i);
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
    if !fits(start, width) {
        return None;
    }
    let mut packed = 0;
    for i in 0..width {
        let pos = position(start + i);
        let byte = unsafe { read((START + pos / 8) as *const u8) };
        packed |= ((byte as u32 >> (pos % 8)) & 1) << i;
    }
    Some(packed)
}

// Exercise every bit offset and width on real guest memory before input.
pub fn exercise() {
    for start in 0..32 {
        for width in 1..=32 {
            let mask = u32::MAX >> (32 - width);
            for code in [0, mask, 0x91284b73 & mask] {
                store(PRIOR, start << 10);
                assert!(append(code, width));
                let expected = (EMPTY & !mask.rotate_left(start)) | code.rotate_left(start);
                assert_eq!(load(START), expected);
                publish(1);
                assert!(!append(code, width));
                let y = mask.reverse_bits();
                assert_eq!(extract(!y), Some(code));
                retire(width);
                assert_eq!(offset(), (start + width) & 31);
                assert_eq!(load(START), EMPTY);
                assert_eq!(load(START + 4), EMPTY);
            }
        }
    }
    store(PRIOR, 0);
    assert!(!append(0, 0));
    assert!(!append(0, 33));
    store(PRIOR, 32 << 10);
    assert!(!append(0, 1));
    assert_eq!(extract(0), None);
    store(PRIOR, 0);
    say("exercised");
    field(3072);
    byte(10);
}
