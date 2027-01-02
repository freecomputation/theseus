// Ordinary user process. No kernel boot, privileged I/O or physical addressing.
use std::cell::Cell;
use std::io::{stdin, stdout, Read, Write};

#[path = "../../future/guest.rs"]
mod guest;
#[path = "../../equivalence/model.rs"]
mod model;

const LIVE: u32 = 0;
const COUNT: u32 = 101;
thread_local! {
    static PAGE: Cell<[u32; 10]> = Cell::new([0; 10]);
}

fn load(addr: u32) -> u32 {
    PAGE.with(|p| p.get()[(addr / 4) as usize])
}
fn persist(s: &[u32; 9], raw: usize) {
    let mut page = [0; 10];
    page[..9].copy_from_slice(s);
    page[9] = raw as u32;
    PAGE.with(|p| p.set(page));
}
fn snapshot(addr: u32) -> [u32; 9] {
    std::array::from_fn(|j| load(addr + 4 * j as u32))
}
fn wipe(addr: u32, len: u32) {
    assert_eq!((addr, len), (LIVE, 40));
    PAGE.with(|p| p.set([0; 10]));
}
fn restore(g: u32, stream: u32) -> [u32; 9] {
    // Rebuild the deterministic arithmetic by iteration in this adapter.
    let mut s = model::START;
    for _ in 0..g {
        model::dispatch(&mut s, 0, false);
    }
    s[8] = stream;
    s
}

fn input(n: u32) -> u32 {
    let mut buf = [0; 8];
    let digits = &mut buf[..n as usize];
    stdin().read_exact(digits).unwrap();
    u32::from_str_radix(std::str::from_utf8(digits).unwrap(), 16).unwrap()
}
fn say(s: &str) {
    print!("{}", s);
    stdout().flush().unwrap();
}
fn field(x: u32) {
    print!(" {:08x}", x);
}
fn byte(v: u8) {
    say(&char::from(v).to_string());
}

fn main() {
    guest::run()
}
