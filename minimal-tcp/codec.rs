// A fixed layout for the capstone i386 ABI. Used unchanged by guest and replay.
pub type Full = [u8; 460];
pub type Wire = [u8; 338];

fn nibble(b: u8) -> Option<u8> {
    match b {
        b'0'..=b'9' => Some(b - b'0'),
        b'a'..=b'f' => Some(b - b'a' + 10),
        _ => None,
    }
}
fn digit(b: u8) -> u8 {
    if b < 10 {
        b'0' + b
    } else {
        b'a' + (b - 10)
    }
}
pub fn pack(src: &[u8], dst: &mut [u8]) -> Option<()> {
    for (pair, out) in src.chunks_exact(2).zip(dst) {
        *out = nibble(pair[0])? << 4 | nibble(pair[1])?;
    }
    Some(())
}
pub fn expand(src: &[u8], dst: &mut [u8]) {
    for (&b, pair) in src.iter().zip(dst.chunks_exact_mut(2)) {
        pair[0] = digit(b >> 4);
        pair[1] = digit(b & 15);
    }
}
fn read32(b: &[u8; 4]) -> u32 {
    u32::from_le_bytes(*b)
}
fn write(dst: &mut [u8], src: &[u8]) {
    // Avoid a libc memcpy dependency in the freestanding guest.
    for (out, v) in dst.iter_mut().zip(src) {
        unsafe { core::ptr::write_volatile(out, *v) };
    }
}

pub fn report(g: u8, digest: &[u8], out: &mut [u8; 69]) {
    out[0] = b'0' + g / 100;
    out[1] = b'0' + (g / 10) % 10;
    out[2] = b'0' + g % 10;
    out[3] = if g % 2 == 1 { b'a' } else { b'b' };
    expand(digest, &mut out[4..68]);
    out[68] = b'\n';
}

pub fn encode(h: &Full, w: &mut Wire) -> Option<()> {
    write(&mut w[..108], &h[..108]);
    write(&mut w[108..114], &h[112..118]);
    pack(&h[333..365], &mut w[114..130])?;
    pack(&h[119..151], &mut w[130..146])?;
    write(&mut w[146..242], &h[152..248]);
    write(&mut w[242..246], &h[260..264]);
    write(&mut w[246..], &h[368..]);
    Some(())
}

pub fn decode(w: &Wire, h: &mut Full) -> Option<()> {
    let g = read32(w[..4].try_into().ok()?);
    if !(1..=100).contains(&g)
        || (w[112] == 0 && w[113] == 0)
        || w[114..130].iter().zip(&w[130..146]).all(|(a, b)| a == b)
    {
        return None;
    }
    let rcv = read32(w[108..112].try_into().ok()?);
    let isn = rcv.wrapping_sub(40 + 32 * g);
    let snd = (isn ^ 0x74637031).wrapping_add(1 + 69 * g);
    write(&mut h[..108], &w[..108]);
    write(&mut h[108..112], &snd.to_le_bytes());
    write(&mut h[112..118], &w[108..114]);
    h[118] = g as u8;
    expand(&w[130..146], &mut h[119..151]);
    h[151] = 0;
    write(&mut h[152..248], &w[146..242]);
    write(&mut h[248..252], &snd.wrapping_sub(69).to_le_bytes());
    write(&mut h[252..256], &69u32.to_le_bytes());
    write(&mut h[256..260], &32u32.to_le_bytes());
    write(&mut h[260..264], &w[242..246]);
    report(g as u8, &w[146..178], (&mut h[264..333]).try_into().ok()?);
    expand(&w[114..130], &mut h[333..365]);
    h[365] = 0;
    h[366] = 0;
    h[367] = 0;
    write(&mut h[368..], &w[246..]);
    Some(())
}
