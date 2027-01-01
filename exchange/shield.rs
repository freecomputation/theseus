//! Experiments 32 through 36. The jump authorizes consumption of the mailbox.
//! The receiver needs no length, tag, preceding checkpoint or disk read.
use super::*;

const WIDTH: u32 = 48 + cfg!(any(wide, guard)) as u32;
const START_B: bool = cfg!(start_b);

fn send<const N: usize>(dest: u32, frame: [u8; N]) {
    for (i, v) in frame.iter().enumerate() {
        unsafe { write((dest as *mut u8).add(i), *v) };
    }
}

pub fn stage(dest: u32, s: &[u32; 9], cursor: u32) {
    let g = s[0];
    // Read the actual outgoing task page. A slice comparison can introduce
    // a libc bcmp dependency in this freestanding build.
    for (i, word) in restore(g, s[8]).iter().enumerate() {
        assert_eq!(*word, load(LIVE + 4 * i as u32));
    }
    if cfg!(guard) {
        send(dest, ready::guard_encode(g, cursor, s[8]).unwrap());
    } else if cfg!(bare) {
        send(dest, ready::bare_encode(g, cursor, s[8]).unwrap());
    } else if cfg!(side) {
        // Derive the phase from the live state even for a misconfigured build.
        send(dest, ready::side_encode(g, cursor, s[8]).unwrap());
    } else if cfg!(wide) {
        send(dest, ready::wide_encode(g, cursor, s[8]).unwrap());
    } else if cfg!(phase) {
        // The other kernel is about to receive cut g.
        assert_eq!(g & 1 == 1, B == START_B);
        send(dest, ready::phase_encode(g, cursor, s[8]).unwrap());
    } else if cfg!(hole) {
        // A perfectly formed Hamming word outside the set of ready reports.
        send(dest, ready::protected::encode(779u64 << 32).unwrap());
    } else {
        send(dest, ready::encode(g, cursor, s[8]).unwrap());
    }

    // Mutate the stored bytes in the test sender. The receiver gets no mask.
    let flip = |pos: u32| {
        assert!((1..=WIDTH.div_ceil(8) * 8).contains(&pos));
        let p = (dest + (pos - 1) / 8) as *mut u8;
        unsafe { write(p, read(p) ^ (1 << ((pos - 1) % 8))) };
    };
    if cfg!(mend) {
        flip(1 + (g - 1) % WIDTH);
    } else if cfg!(far) {
        flip(16);
        flip(33);
    } else if cfg!(alias) {
        flip(1);
        flip(2);
    } else if cfg!(cross) {
        flip(16);
        flip(32);
    } else if cfg!(mixed) {
        flip(3);
        flip(WIDTH);
    } else if cfg!(joint) {
        flip(3);
    } else if cfg!(jointpar) {
        flip(48);
    } else if cfg!(padding) {
        flip(50);
    }
}

fn frame<const N: usize>() -> [u8; N] {
    core::array::from_fn(|i| unsafe { read((MAIL as *const u8).add(i)) })
}

// The sender still writes all seven bytes. Only a tentative repair of a
// prefix bit needs the final coordinate to distinguish one fault from two.
fn lazy() -> Option<(u32, u32, u32, u8)> {
    let hint = B != START_B;
    let short = frame::<6>();
    let candidate = ready::bare_decode(short, hint);
    let fetch = matches!(candidate, Some((_, _, _, status)) if status & 127 != 0);
    let last = if fetch {
        unsafe { read((MAIL + 6) as *const u8) }
    } else {
        0
    };
    say("extra");
    field(fetch as u32);
    byte(10);
    if !fetch {
        return candidate;
    }
    let [a, b, c, d, e, f] = short;
    ready::guard_decode([a, b, c, d, e, f, last], hint)
}

pub fn recover() -> Option<([u32; 9], usize)> {
    // The peer verifies physical bytes and the cleared former slot here.
    say("sealed\n");
    assert_eq!(input(1), 11);
    let (g, cursor, stream, corrected) = if cfg!(lazy) {
        lazy()?
    } else if cfg!(guard) {
        ready::guard_decode(frame(), B != START_B)?
    } else if cfg!(bare) {
        ready::bare_decode(frame(), B != START_B)?
    } else if cfg!(side) {
        ready::side_decode(frame(), B != START_B)?
    } else if cfg!(wide) {
        ready::wide_decode(frame())?
    } else if cfg!(phase) {
        ready::phase_decode(frame(), B != START_B)?
    } else {
        ready::decode(frame())?
    };
    let raw = rotor::decode(cursor as usize)?;
    say("corrected");
    field(corrected as u32);
    byte(10);
    Some((restore(g, stream), raw))
}
