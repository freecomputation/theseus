#![no_std]
mod codec;
use codec::{Full, Wire};

// Both entry points require separate, initialized, correctly sized arrays.
// The sender owns the writable mailbox. The receiver never mutates it.
#[no_mangle]
pub extern "C" fn tcp_encode(h: &Full, out: &mut Wire, reverse: u32) -> u32 {
    if codec::encode(h, out).is_none() {
        return 0;
    }
    #[cfg(deny_queue)]
    {
        out[114] ^= 1;
    }
    #[cfg(deny_cursor)]
    {
        out[108] ^= 1;
    }
    if reverse != 0 {
        out.reverse()
    }
    1
}

#[no_mangle]
pub extern "C" fn tcp_decode(input: &Wire, h: &mut Full, reverse: u32) -> u32 {
    if reverse != 0 {
        let w = core::array::from_fn(|i| input[337 - i]);
        codec::decode(&w, h).is_some() as u32
    } else {
        codec::decode(input, h).is_some() as u32
    }
}
