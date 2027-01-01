//! Experiments 32-35. Rank the complete ready report without a prior
//! checkpoint. The side-bit format can repair a wrong parity estimate.
#[path = "extended.rs"]
mod extended;
#[path = "phase.rs"]
mod phase;
#[path = "protected.rs"]
pub mod protected;
#[path = "side.rs"]
mod side;
#[path = "split.rs"]
mod split;

fn width(g: u32) -> u32 {
    (g + 1).min(8)
}

fn rank(g: u32, cursor: u32, stream: u32) -> Option<u64> {
    if !(1..=100).contains(&g) || cursor >= 8 {
        return None;
    }
    let extra = cursor.wrapping_sub(g) & 7;
    if extra >= width(g) {
        return None;
    }
    // Sizes 2 through 7 sum to 27. Each subsequent group has size 8.
    let base = if g < 7 {
        (g - 1) * (g + 2) / 2
    } else {
        27 + (g - 7) * 8
    };
    Some(((base + extra) as u64) << 32 | stream as u64)
}

fn unrank((data, corrected): (u64, u8)) -> Option<(u32, u32, u32, u8)> {
    let mut index = (data >> 32) as u32;
    for g in 1..=100 {
        if index < width(g) {
            return Some((g, (g + index) & 7, data as u32, corrected));
        }
        index -= width(g);
    }
    None
}

pub fn encode(g: u32, cursor: u32, stream: u32) -> Option<[u8; 6]> {
    protected::encode(rank(g, cursor, stream)?)
}

pub fn decode(frame: [u8; 6]) -> Option<(u32, u32, u32, u8)> {
    unrank(protected::decode(frame)?)
}

// Experiment 33. One extra overall parity bit, either on the full rank
// or on the shorter rank for a trusted, strictly alternating schedule.
pub fn wide_encode(g: u32, cursor: u32, stream: u32) -> Option<[u8; 7]> {
    extended::encode(rank(g, cursor, stream)?)
}

pub fn wide_decode(frame: [u8; 7]) -> Option<(u32, u32, u32, u8)> {
    unrank(extended::decode(frame)?)
}

fn phase_rank(g: u32, cursor: u32, stream: u32) -> Option<u64> {
    if !(1..=100).contains(&g) || cursor >= 8 {
        return None;
    }
    let extra = cursor.wrapping_sub(g) & 7;
    if extra >= width(g) {
        return None;
    }
    let mut index = extra;
    let mut i = if g & 1 == 1 { 1 } else { 2 };
    while i < g {
        index += width(i);
        i += 2;
    }
    Some((u64::from(index) << 32) | u64::from(stream))
}

fn phase_unrank(data: u64, odd: bool, corrected: u8) -> Option<(u32, u32, u32, u8)> {
    let mut index = (data >> 32) as u32;
    let mut g = if odd { 1 } else { 2 };
    while g <= 100 {
        if index < width(g) {
            return Some((g, (g + index) & 7, data as u32, corrected));
        }
        index -= width(g);
        g += 2;
    }
    None
}

pub fn phase_encode(g: u32, cursor: u32, stream: u32) -> Option<[u8; 6]> {
    phase::encode(phase_rank(g, cursor, stream)?)
}

pub fn phase_decode(frame: [u8; 6], odd: bool) -> Option<(u32, u32, u32, u8)> {
    let (data, corrected) = phase::decode(frame)?;
    phase_unrank(data, odd, corrected)
}

// Experiment 34. Code the phase from the sender's actual generation.
// Use the corrected phase for unranking, never the unverified hint.
pub fn side_encode(g: u32, cursor: u32, stream: u32) -> Option<[u8; 6]> {
    side::encode(phase_rank(g, cursor, stream)?, g & 1 == 1)
}

pub fn side_decode(frame: [u8; 6], hint: bool) -> Option<(u32, u32, u32, u8)> {
    let (data, odd, corrected) = side::decode(frame, hint)?;
    phase_unrank(data, odd, corrected)
}

// Experiment 35. Recover the phase from the frame, using the hint only
// to report a mismatch. The high status bit is independent of position.
pub fn bare_encode(g: u32, cursor: u32, stream: u32) -> Option<[u8; 6]> {
    split::encode6(phase_rank(g, cursor, stream)?, g & 1 == 1)
}

pub fn bare_decode(frame: [u8; 6], hint: bool) -> Option<(u32, u32, u32, u8)> {
    let (data, odd, status) = split::decode6(frame, hint)?;
    phase_unrank(data, odd, status)
}

pub fn guard_encode(g: u32, cursor: u32, stream: u32) -> Option<[u8; 7]> {
    split::encode7(phase_rank(g, cursor, stream)?, g & 1 == 1)
}

pub fn guard_decode(frame: [u8; 7], hint: bool) -> Option<(u32, u32, u32, u8)> {
    let (data, odd, status) = split::decode7(frame, hint)?;
    phase_unrank(data, odd, status)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn flip(mut frame: [u8; 6], pos: usize) -> [u8; 6] {
        frame[pos / 8] ^= 1 << (pos % 8);
        frame
    }

    #[test]
    fn all_prefixes_and_single_errors() {
        let mut index = 0u64;
        let mut reachable = 1u8; // bit c means a run can have cursor c
        let mut trials = 0;
        for g in 1..=100 {
            reachable = reachable.rotate_left(1) | reachable.rotate_left(2);
            for j in 0..8 {
                let cursor = (g + j) % 8;
                if reachable & (1 << cursor) == 0 {
                    assert!(encode(g, cursor, 0).is_none());
                    continue;
                }
                for word in [0, u32::MAX, 0x91ad0055, 0x80000000] {
                    let frame = encode(g, cursor, word).unwrap();
                    let data = index << 32 | u64::from(word);
                    assert_eq!(protected::decode(frame), Some((data, 0)));
                    assert_eq!(decode(frame), Some((g, cursor, word, 0)));
                    for i in 0..48 {
                        let got = decode(flip(frame, i));
                        assert_eq!(got, Some((g, cursor, word, (i + 1) as u8)));
                        trials += 1;
                    }
                }
                index += 1;
            }
        }
        assert_eq!(index, 779);
        assert_eq!(trials, 149568);
        for g in [0, 101, u32::MAX] {
            assert!(encode(g, 1, 0).is_none());
        }
        assert!(encode(99, 8, 0).is_none());
        for i in index..1024 {
            assert!(decode(protected::encode(i << 32).unwrap()).is_none());
        }
    }

    #[test]
    fn classify_double_errors_after_the_rank_check() {
        let (mut invalid, mut unused, mut alias) = (0, 0, 0);
        for i in 0..779u64 {
            let frame = protected::encode(i << 32).unwrap();
            let original = decode(frame).unwrap();
            for a in 0..48 {
                for b in a + 1..48 {
                    let damaged = flip(flip(frame, a), b);
                    match decode(damaged) {
                        None if protected::decode(damaged).is_none() => invalid += 1,
                        None => unused += 1,
                        Some((g, c, s, pos)) => {
                            assert_ne!(pos, 0);
                            assert_ne!((g, c, s), (original.0, original.1, original.2));
                            alias += 1;
                        }
                    }
                }
            }
        }
        assert_eq!((invalid, unused, alias), (198645, 24711, 655356));
    }

    #[test]
    fn both_extended_formats() {
        let mut counts = [0u64; 2];
        for g in 1..=100 {
            let odd = g % 2 == 1;
            for j in 0..8 {
                let c = (g + j) % 8;
                let index = &mut counts[odd as usize];
                if j > g {
                    assert!(phase_encode(g, c, 0).is_none());
                    continue;
                }
                let word = g * 65536 + c;
                let six = phase_encode(g, c, word).unwrap();
                let seven = wide_encode(g, c, word).unwrap();
                let data = (*index << 32) | u64::from(word);
                assert_eq!(phase::decode(six), Some((data, 0)));
                assert_eq!(phase_decode(six, odd), Some((g, c, word, 0)));
                assert_eq!(wide_decode(seven), Some((g, c, word, 0)));
                for a in 0..49 {
                    let mut damaged = seven;
                    damaged[a / 8] ^= 1 << (a % 8);
                    let want = Some((g, c, word, (a + 1) as u8));
                    assert_eq!(wide_decode(damaged), want);
                    if a < 48 {
                        assert_eq!(phase_decode(flip(six, a), odd), want);
                    }
                    for b in a + 1..49 {
                        let mut two = damaged;
                        two[b / 8] ^= 1 << (b % 8);
                        assert!(wide_decode(two).is_none());
                        if b < 48 {
                            assert!(phase_decode(flip(flip(six, a), b), odd).is_none());
                        }
                    }
                }
                *index += 1;
            }
        }
        assert_eq!(counts, [391, 388]);
        for odd in [false, true] {
            for i in counts[odd as usize]..512 {
                let frame = phase::encode(i << 32).unwrap();
                assert!(phase_decode(frame, odd).is_none());
            }
        }
        let first = phase_encode(1, 1, 0).unwrap();
        assert_eq!(phase_encode(2, 2, 0), Some(first));
        assert_eq!(phase_decode(first, true), Some((1, 1, 0, 0)));
        assert_eq!(phase_decode(first, false), Some((2, 2, 0, 0)));
    }

    #[test]
    fn joint_errors_in_the_frame_and_phase() {
        let mut counts = [0u64; 2];
        for g in 1..=100 {
            let odd = g % 2 == 1;
            for j in 0..8 {
                let c = (g + j) % 8;
                let word = (g * 65536 + c) ^ 0xe2786274;
                if j > g {
                    assert!(side_encode(g, c, word).is_none());
                    continue;
                }
                counts[odd as usize] += 1;
                let frame = side_encode(g, c, word).unwrap();
                let original = (g, c, word, 0);
                assert_eq!(side_decode(frame, odd), Some(original));
                assert_eq!(side_decode(frame, !odd), Some((g, c, word, 49)));
                for a in 0..48 {
                    let one = flip(frame, a);
                    let want = Some((g, c, word, (a + 1) as u8));
                    assert_eq!(side_decode(one, odd), want);
                    assert!(side_decode(one, !odd).is_none());
                    for b in a + 1..48 {
                        assert!(side_decode(flip(one, b), odd).is_none());
                    }
                }
            }
        }
        assert_eq!(counts, [391, 388]);
        for odd in [false, true] {
            for i in counts[odd as usize]..512 {
                let frame = side::encode(i << 32, odd).unwrap();
                assert!(side_decode(frame, odd).is_none());
                assert!(side_decode(frame, !odd).is_none());
            }
        }
        // The same two triples collided under the earlier phase code.
        let first = side_encode(1, 1, 0).unwrap();
        let second = side_encode(2, 2, 0).unwrap();
        assert_eq!(first, [0, 0x80, 0, 0x80, 0, 0x80]);
        assert_eq!(second, [0; 6]);
        assert_eq!(side_decode(first, false), Some((1, 1, 0, 49)));
        assert_eq!(side_decode(second, true), Some((2, 2, 0, 49)));
    }

    #[test]
    fn separate_frame_errors_from_bad_estimates() {
        let (mut wrong, mut refused, mut guarded) = (0, 0, 0);
        for g in 1u32..=100 {
            let odd = g % 2 != 0;
            for j in 0..width(g) {
                let c = (g + j) % 8;
                let word = (g * 65536 + c) ^ 0xe2786274;
                let short = bare_encode(g, c, word).unwrap();
                let long = guard_encode(g, c, word).unwrap();
                assert_eq!(short, side_encode(g, c, word).unwrap());
                assert_eq!(short[..], long[..6]);
                assert_eq!(long[6], odd as u8);
                for hint in [false, true] {
                    let flag = if hint == odd { 0 } else { 128 };
                    let clean = Some((g, c, word, flag));
                    assert_eq!(bare_decode(short, hint), clean);
                    assert_eq!(guard_decode(long, hint), clean);
                    for a in 0..49 {
                        let want = Some((g, c, word, flag | (a + 1) as u8));
                        let mut damaged = long;
                        damaged[a / 8] ^= 1 << (a % 8);
                        assert_eq!(guard_decode(damaged, hint), want);
                        if a < 48 {
                            assert_eq!(bare_decode(flip(short, a), hint), want);
                        }
                        for b in a + 1..49 {
                            let mut two = damaged;
                            two[b / 8] ^= 1 << (b % 8);
                            assert!(guard_decode(two, hint).is_none());
                            guarded += 1;
                            if b < 48 {
                                let pair = flip(flip(short, a), b);
                                if let Some((other, _, _, status)) = bare_decode(pair, hint) {
                                    assert_ne!(other % 2, g % 2);
                                    assert_eq!(status >= 128, hint == odd);
                                    wrong += 1;
                                } else {
                                    refused += 1;
                                }
                            }
                        }
                    }
                }
            }
        }
        assert_eq!(guarded, 2 * 916104);
        assert_eq!((wrong, refused), (2 * 571104, 2 * 307608));
    }
}
