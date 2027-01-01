//! Experiment 29. One trusted checkpoint, published before serial input.
use super::*;

pub const PRIOR: u32 = 0xa00000;
pub const TAG: u32 = 0x52455331;

pub fn save(s: &[u32; 9], cursor: u32) {
    let pos = if cfg!(dense) { packed::offset() } else { 0 };
    store(PRIOR, (pos << 10) | (s[0] << 3) | cursor);
    store(PRIOR + 4, s[8]);
}

pub fn stage(dest: u32, request: u32, cmd: u32) -> bool {
    let d = (load(PRIOR) >> 3) & 127;
    let y = request ^ request.wrapping_add(d);
    let mut packed = 0;
    let mut k = 0;
    for i in 0..32 {
        if i == 31 || (y >> i) & 1 == 0 {
            packed |= ((request >> i) & 1) << k;
            k += 1;
        }
    }
    if cfg!(flip) {
        packed ^= 1 << (k - 1);
    }
    if cfg!(dense) {
        if cfg!(oneflip) && d == 1 {
            assert_eq!(k, 1);
            packed ^= 1;
        }
        return packed::append(packed, k);
    }
    store(dest, packed);
    store(dest + 4, cmd);
    true
}

// Read the whole first sector through the successor's own PIO width.
fn word() -> u32 {
    unsafe {
        let port = 0x1f0u16;
        if B {
            let v: u32;
            asm!("in eax, dx",in("dx")port,out("eax")v,options(nostack));
            v
        } else {
            let lo: u16;
            let hi: u16;
            asm!("in ax, dx",in("dx")port,out("ax")lo,options(nostack));
            asm!("in ax, dx",in("dx")port,out("ax")hi,options(nostack));
            (hi as u32) << 16 | lo as u32
        }
    }
}

fn observe(cursor: u32) -> Option<u32> {
    put(0x1f6, 0xe0);
    delay();
    wait(false);
    put(0x1f2, 1);
    put(0x1f3, 8 + cursor as u8);
    put(0x1f4, 0);
    put(0x1f5, 0);
    put(0x1f7, 0x20);
    delay();
    wait(true);
    let first = word();
    let mut valid = true;
    for i in 1..128 {
        valid &= word() == first.rotate_left(i & 31) ^ i;
    }
    delay();
    wait(false);
    valid.then_some(first)
}

fn unpack(d: u32, y: u32, packed: u32) -> Option<(u32, u32)> {
    let mut request = 0;
    let mut k = 0;
    for i in 0..32 {
        let bit = if i == 31 || (y >> i) & 1 == 0 {
            let free = (packed >> k) & 1;
            k += 1;
            free
        } else {
            // The next carry fixes this bit.
            ((y ^ d) >> (i + 1)) & 1
        };
        request |= bit << i;
    }
    if (k < 32 && packed >> k != 0) || request ^ request.wrapping_add(d) != y {
        return None;
    }
    Some((request, k))
}

pub fn recover() -> Option<([u32; 9], usize)> {
    let head = load(PRIOR);
    let d = if cfg!(dense) { head & 1023 } else { head } >> 3;
    let cursor = head & 7;
    let cmd = if cfg!(dense) {
        packed::inspect()?
    } else {
        if load(MAIL + 8) != TAG {
            return None;
        }
        load(MAIL + 4)
    };
    if d >= 100 || cmd > 1 {
        return None;
    }
    let before = load(PRIOR + 4).rotate_left(5);
    let first = observe(cursor)?;
    let mut s = restore(d + 1, 0);
    let y = first ^ cursor.wrapping_mul(0x9e3779b9) ^ s[0] * 0x01010101 ^ s[6] ^ before;
    let packed = if cfg!(dense) {
        packed::extract(y)?
    } else {
        load(MAIL)
    };
    let (request, width) = unpack(d, y, packed)?;
    if cfg!(dense) {
        store(PRIOR, (packed::offset() + width) << 10);
    }
    s[8] = before ^ request.wrapping_add(d);
    let (next, _) = rotor::step_code(cursor as usize, cmd as usize)?;
    say("recover");
    for v in [d + 1, first, y, width, packed, request] {
        field(v);
    }
    byte(10);
    Some((s, rotor::decode(next)?))
}
