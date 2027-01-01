//! Fixed-width records for recovering the 4 KiB write at an unknown cut.
//! The decoder receives no cursor. High bits in an incomplete byte are zero.
pub const S: usize = 512;
pub const N: usize = 8 * S;
pub const K: usize = N - S;

#[derive(Copy, Clone, PartialEq, Eq, Debug)]
pub enum Mode {
    Replay,
    Marker,
    Binary,
    Unary,
    Oriented,
}

pub const MODES: [Mode; 5] = [
    Mode::Replay,
    Mode::Marker,
    Mode::Binary,
    Mode::Unary,
    Mode::Oriented,
];

fn weight(bytes: &[u8]) -> usize {
    bytes.iter().map(|x| x.count_ones() as usize).sum()
}

impl Mode {
    pub fn bits(self) -> usize {
        K * 8
            + match self {
                Self::Replay => 0,
                Self::Marker | Self::Oriented => 1,
                Self::Binary => 3,
                Self::Unary => 6,
            }
    }

    // Initial record just after the first sector. For oriented storage,
    // ensure the next sector has plenty of ones for all later markers.
    fn initial(self, tail: &[u8]) -> Vec<u8> {
        assert_eq!(tail.len(), K);
        if self == Self::Replay {
            return tail.to_vec();
        }
        let mut b = vec![0; K + 1];
        b[1..].copy_from_slice(tail);
        match self {
            Self::Marker => b[0] = 1,
            Self::Unary => b[0] = 63,
            Self::Oriented if weight(&b[1..=S]) < 4 * S => {
                b[0] = 1;
                for x in &mut b[1..=S] {
                    *x = !*x
                }
            }
            _ => (),
        }
        b
    }

    // Move one sector forward. next is the number of sectors now done.
    fn advance(self, b: &mut [u8], next: usize) {
        assert!((2..=7).contains(&next));
        let lo = 1 + (next - 2) * S;
        match self {
            Self::Replay => (),
            Self::Marker => {
                b[lo - 1] = 0;
                b[lo..lo + S].fill(0);
                b[lo + S - 1] = 1;
            }
            Self::Binary => {
                b[lo..lo + S].fill(0);
                b[0] = (next - 1) as u8;
            }
            Self::Unary => {
                b[lo..lo + S].fill(0);
                b[0] >>= 1;
            }
            Self::Oriented => {
                b[0] = 0;
                if next > 2 {
                    b[lo..lo + S].fill(0)
                }
                let mut keep = 7 - next;
                for byte in &mut b[1..=S] {
                    for bit in 0..8 {
                        if *byte & (1 << bit) != 0 {
                            if keep == 0 {
                                *byte &= !(1 << bit)
                            } else {
                                keep -= 1
                            }
                        }
                    }
                }
                assert_eq!(keep, 0);
            }
        }
    }

    pub fn encode(self, tail: &[u8], cut: usize) -> Vec<u8> {
        assert!(cut >= S && cut < N && cut % S == 0);
        let mut b = self.initial(tail);
        for next in 2..=cut / S {
            let old = b.clone();
            self.advance(&mut b, next);
            if matches!(self, Self::Unary | Self::Oriented) {
                assert!(old.iter().zip(&b).all(|(a, z)| z & !a == 0), "bit was set");
            }
        }
        b
    }

    pub fn decode(self, b: &[u8]) -> Option<(usize, Vec<u8>)> {
        if b.len() != self.bits().div_ceil(8) {
            return None;
        }
        let h = b[0];
        let sector = match self {
            Self::Replay => return Some((S, b.to_vec())),
            Self::Marker => {
                let index = b.iter().position(|&v| v != 0)?;
                if index % S != 0 || b[index] != 1 {
                    return None;
                }
                index / S + 1
            }
            Self::Binary => 1 + usize::from(h),
            Self::Unary => {
                let n = h.count_ones();
                if n > 6 || h != ((1u16 << n) - 1) as u8 {
                    return None;
                }
                7 - n as usize
            }
            Self::Oriented => {
                let w = weight(&b[1..=S]);
                if w >= 4 * S {
                    if h > 1 || (h == 1 && w == 4 * S) {
                        return None;
                    }
                    let mut t = b[1..].to_vec();
                    if h == 1 {
                        for x in &mut t[..S] {
                            *x = !*x
                        }
                    }
                    return Some((S, t));
                }
                if h != 0 || w > 5 {
                    return None;
                }
                7 - w
            }
        };
        if !(1..=7).contains(&sector) {
            return None;
        }
        let pos = 1 + (sector - 1) * S;
        if self != Self::Marker {
            let start = if self == Self::Oriented { 1 + S } else { 1 };
            if b[start..pos].iter().any(|&x| x != 0) {
                return None;
            }
        }
        Some((sector * S, b[pos..].to_vec()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn all_weights_and_cuts() {
        let mut tail = vec![0u8; K];
        for i in S..K {
            tail[i] = (i * 17 + i / 193) as u8
        }
        for w in 0..=8 * S {
            for m in MODES {
                let mut b = m.initial(&tail);
                for sector in 1..=7 {
                    if sector > 1 {
                        let old = b.clone();
                        m.advance(&mut b, sector);
                        if matches!(m, Mode::Unary | Mode::Oriented) {
                            assert!(b.iter().zip(old).all(|(&x, y)| x & !y == 0));
                        }
                    }
                    let expected = if m == Mode::Replay { S } else { sector * S };
                    let (cut, data) = m.decode(&b).unwrap();
                    assert_eq!(cut, expected);
                    assert_eq!(data, &tail[cut - S..]);
                }
            }
            if w < 8 * S {
                tail[w / 8] |= 1 << (w % 8)
            }
        }
    }

    #[test]
    fn malformed() {
        let tail = vec![0; K];
        for m in MODES {
            let mut b = m.encode(&tail, 2 * S);
            assert!(m.decode(&b[..b.len() - 1]).is_none());
            b.push(0);
            assert!(m.decode(&b).is_none());
            if m != Mode::Replay {
                b.pop();
                b[0] |= 128;
                assert!(m.decode(&b).is_none());
            }
        }
        for (m, h) in [
            (Mode::Binary, 7),
            (Mode::Unary, 5),
            (Mode::Marker, 2),
            (Mode::Oriented, 1),
        ] {
            let mut b = vec![0; K + 1];
            b[0] = h;
            assert!(m.decode(&b).is_none());
        }
        let mut b = vec![0; K + 1];
        assert!(Mode::Marker.decode(&b).is_none());
        b[2] = 1;
        assert!(Mode::Marker.decode(&b).is_none());
        b[2] = 63;
        assert!(Mode::Oriented.decode(&b).is_none());
        for m in [Mode::Unary, Mode::Binary, Mode::Oriented] {
            let mut b = m.encode(&tail, 4 * S);
            b[S + 1] = 1;
            assert!(m.decode(&b).is_none());
        }
    }
}
