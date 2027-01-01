//! Experiment 32. All data needed for a ready report in a six-byte frame.
//! The receiver gets neither a generation hint nor the preceding checkpoint.
#[path = "protected.rs"]
pub mod protected;

fn width(g: u32) -> u32 {
    (g + 1).min(8)
}

pub fn encode(g: u32, cursor: u32, stream: u32) -> Option<[u8; 6]> {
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
    protected::encode(((base + extra) as u64) << 32 | stream as u64)
}

pub fn decode(frame: [u8; 6]) -> Option<(u32, u32, u32, u8)> {
    let (data, corrected) = protected::decode(frame)?;
    let mut index = (data >> 32) as u32;
    for g in 1..=100 {
        if index < width(g) {
            return Some((g, (g + index) & 7, data as u32, corrected));
        }
        index -= width(g);
    }
    None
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
}
