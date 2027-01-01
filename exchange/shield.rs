//! A six-byte transfer into the successor's existing mailbox.
//! Only the jump authorizes consumption. No separate tag or length.
use super::*;

pub fn stage(dest: u32, s: &[u32; 9], cursor: u32) {
    let g = s[0];
    // Read the actual outgoing task page. A slice comparison can introduce
    // a libc bcmp dependency in this freestanding build.
    for (i, word) in restore(g, s[8]).iter().enumerate() {
        assert_eq!(*word, load(LIVE + 4 * i as u32));
    }
    let frame = if cfg!(hole) {
        // A perfectly formed Hamming word outside the set of ready reports.
        ready::protected::encode(779u64 << 32).unwrap()
    } else {
        ready::encode(g, cursor, s[8]).unwrap()
    };
    for (i, v) in frame.iter().enumerate() {
        unsafe { write((dest as *mut u8).add(i), *v) };
    }

    // Mutate the stored bytes in the test sender. The receiver gets no mask.
    let flip = |pos: u32| {
        assert!((1..=48).contains(&pos));
        let p = (dest + (pos - 1) / 8) as *mut u8;
        unsafe { write(p, read(p) ^ (1 << ((pos - 1) % 8))) };
    };
    if cfg!(mend) {
        flip(1 + (g - 1) % 48);
    } else if cfg!(far) {
        flip(16);
        flip(33);
    } else if cfg!(alias) {
        flip(1);
        flip(2);
    }
}

pub fn recover() -> Option<([u32; 9], usize)> {
    // The peer verifies physical bytes and the cleared former slot here.
    say("sealed\n");
    assert_eq!(input(1), 11);
    let frame = core::array::from_fn(|i| unsafe { read((MAIL as *const u8).add(i)) });
    let (g, cursor, stream, corrected) = ready::decode(frame)?;
    let raw = rotor::decode(cursor as usize)?;
    say("corrected");
    field(corrected as u32);
    byte(10);
    Some((restore(g, stream), raw))
}
