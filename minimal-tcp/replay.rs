//! Exact round trips, including diagnostic counters, alignment and seals.
mod codec;
use codec::{Full, Wire};
use std::io::{self, BufRead};

fn word(b: &[u8]) -> u32 {
    u32::from_le_bytes(b.try_into().unwrap())
}

// First, keep every original byte except the redundant 69-byte report
// and the four redundant bits per hex digit in the queued request.
fn intermediate(h: &Full) -> [u8; 375] {
    let mut w = [0u8; 375];
    w[..264].copy_from_slice(&h[..264]);
    codec::pack(&h[333..365], &mut w[264..280]).unwrap();
    w[280..].copy_from_slice(&h[365..]);
    w
}
fn restore(w: &[u8; 375]) -> Full {
    let mut h = [0u8; 460];
    h[..264].copy_from_slice(&w[..264]);
    codec::report(w[0], &w[152..184], (&mut h[264..333]).try_into().unwrap());
    codec::expand(&w[264..280], &mut h[333..365]);
    h[365..].copy_from_slice(&w[280..]);
    h
}
fn round_trip(h: &Full) -> Wire {
    assert_eq!(&restore(&intermediate(h)), h);
    let mut w = [0u8; 338];
    codec::encode(h, &mut w).expect("non-hex record");
    // Poison every byte, including alignment and string terminator.
    let mut out = [0xa5; 460];
    codec::decode(&w, &mut out).expect("malformed compact record");
    assert_eq!(&out, h);
    w
}
fn main() {
    let mut count = 0;
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        let mut h = [0u8; 460];
        assert_eq!(line.len(), 920);
        codec::pack(line.as_bytes(), &mut h).unwrap();
        count += 1;
        assert_eq!(word(&h[..4]), count);
        round_trip(&h);
    }
    assert_eq!(count, 100);
    println!("{count} exact round trips at 375 and 338 bytes, including all 460 original bytes");
}

#[cfg(test)]
mod tests {
    use super::*;
    fn fixture(g: u32, port: u16, isn: u32) -> (Wire, Full) {
        let mut w = [0x55; 338];
        w[..4].copy_from_slice(&g.to_le_bytes());
        let rcv = isn.wrapping_add(40 + 32 * g);
        w[108..112].copy_from_slice(&rcv.to_le_bytes());
        w[112..114].copy_from_slice(&port.to_le_bytes());
        w[114..130].fill(0xff);
        w[242..246].fill(0xff);
        let mut h = [0u8; 460];
        codec::decode(&w, &mut h).unwrap();
        (w, h)
    }
    #[test]
    fn wraps_both_cursors_and_formats_both_roles() {
        for g in 1..=100u32 {
            for port in [1, 32768, 65535] {
                for isn in [
                    0,
                    u32::MAX,
                    u32::MAX - (39 + 32 * g),
                    0x74637031 ^ (u32::MAX - 69 * g),
                    0x74637031 ^ (u32::MAX - 69 * (g - 1)),
                ] {
                    let (w, h) = fixture(g, port, isn);
                    let seq = (isn ^ 0x74637031).wrapping_add(1 + 69 * (g - 1));
                    assert_eq!(word(&h[248..252]), seq);
                    assert_eq!(word(&h[108..112]), seq.wrapping_add(69));
                    let role = if g % 2 == 1 { 'a' } else { 'b' };
                    assert_eq!(
                        &h[264..333],
                        format!("{g:03}{role}{}\n", "55".repeat(32)).as_bytes()
                    );
                    assert_eq!(round_trip(&h), w);
                }
            }
        }
    }
    #[test]
    fn each_bit_has_a_distinguishing_continuation() {
        let (w, h) = fixture(50, 3, 0x12345678);
        for i in 0..176 {
            let mut altered = w;
            altered[108 + i / 8] ^= 1 << (i % 8);
            // Keep other context fixed. Seal bytes are inert here.
            let mut next = [0; 460];
            codec::decode(&altered, &mut next).unwrap();
            let header = next[112..118] != h[112..118];
            let delivery = next[333..365] != h[333..365];
            assert_eq!((header, delivery), (i < 48, i >= 48));
        }
    }
    #[test]
    fn reject_malformed_or_inconsistent_context() {
        let (w, mut h) = fixture(7, 1, 0);
        for start in [0, 112, 114] {
            let mut bad = w;
            match start {
                0 => bad[..4].fill(0),
                112 => bad[112..114].fill(0),
                _ => bad.copy_within(130..146, 114),
            }
            assert_eq!(codec::decode(&bad, &mut h), None);
        }
        let mut bad = w;
        bad[0] = 101;
        assert_eq!(codec::decode(&bad, &mut h), None);
        for i in [119, 150, 333, 364] {
            let mut copy = h;
            copy[i] = b'G';
            assert_eq!(codec::encode(&copy, &mut bad), None);
        }
        // Omitted fields must be canonical. The guest checks its existing
        // seal on restore, and the offline checker compares all bytes.
        for i in [108, 118, 151, 248, 252, 256, 264, 332, 365, 367] {
            let mut copy = h;
            copy[i] ^= 1;
            codec::encode(&copy, &mut bad).unwrap();
            assert_eq!(bad, w);
            let mut restored = [0; 460];
            codec::decode(&bad, &mut restored).unwrap();
            assert_ne!(restored, copy);
        }
    }
}
