//! Two separately linked, freestanding i686 kernels. Disposable QEMU only.
#![no_std]
#![no_main]
use core::arch::{asm, global_asm};
use core::ptr::{read_volatile as read, write_volatile as write};
#[path = "../equivalence/model.rs"]
mod model;
mod packed;
mod ready;
mod residual;
mod rotor;
mod shield;
const B: bool = cfg!(beta);
const BASE: u32 = if B { 0x400000 } else { 0x200000 };
const OTHER: u32 = 0x600000 - BASE;
const TARGET_IMAGE: u32 = if B { 0x800000 } else { 0x900000 };
const SLOT: u32 = 0x80000;
const CODE: u32 = 0x10000;
const MAIL: u32 = BASE + CODE;
const PD: u32 = BASE + 0x11000;
const LIVE: u32 = 0x1000000;
const BOOT: u32 = 0x2badb002;
const MAGIC: u32 = 0x54484f35;
const COUNT: u32 = 101;

global_asm!(r#"
.section .multiboot,"a"
.long 0x1badb002,0,-0x1badb002
.section .entry,"ax"
.global entry
entry:
    cli
    cld
    mov esp, {stack}
    mov edx,cr0
    and edx,-13
    or edx,2
    mov cr0,edx
    mov edx,cr4
    or edx,0x600
    mov cr4,edx
    sub esp,12
    push eax
    call start
    ud2
"#,stack=const BASE+SLOT);

fn load(addr: u32) -> u32 {
    unsafe { read(addr as *const u32) }
}
fn store(addr: u32, v: u32) {
    unsafe { write(addr as *mut u32, v) }
}
fn wipe(addr: u32, n: u32) {
    for i in (0..n).step_by(4) {
        store(addr + i, 0)
    }
    for i in (0..n).step_by(4) {
        assert_eq!(load(addr + i), 0)
    }
}
fn put(port: u16, v: u8) {
    unsafe { asm!("out dx, al",in("dx") port,in("al") v,options(nostack)) }
}
fn get(port: u16) -> u8 {
    let v;
    unsafe { asm!("in al, dx",in("dx") port,out("al") v,options(nostack)) }
    v
}
fn uart() {
    put(0x3f9, 0);
    put(0x3fb, 0x80);
    put(0x3f8, 1);
    put(0x3f9, 0);
    put(0x3fb, 3);
    put(0x3fa, if B { 0xc7 } else { 7 });
    put(0x3fc, 3);
}
fn byte(v: u8) {
    // B waits for the transmitter to drain. A uses holding-register space.
    let mask = if B { 0x40 } else { 0x20 };
    while get(0x3fd) & mask == 0 {
        core::hint::spin_loop()
    }
    put(0x3f8, v);
}
fn say(s: &str) {
    for v in s.bytes() {
        byte(v)
    }
}
fn field(x: u32) {
    byte(b' ');
    for j in (0..8).rev() {
        byte(b"0123456789abcdef"[((x >> (4 * j)) & 15) as usize]);
    }
}
fn input(n: u32) -> u32 {
    let mut v = 0;
    for _ in 0..n {
        while get(0x3fd) & 1 == 0 {
            core::hint::spin_loop()
        }
        v = (v << 4)
            | match get(0x3f8) {
                d @ b'0'..=b'9' => (d - 48) as u32,
                d @ b'a'..=b'f' => (d - 87) as u32,
                _ => panic!(),
            };
    }
    v
}
fn exit(code: u8) -> ! {
    while get(0x3fd) & 0x40 == 0 {
        core::hint::spin_loop()
    }
    put(0xf4, code);
    loop {
        core::hint::spin_loop()
    }
}
#[panic_handler]
fn panic(info: &core::panic::PanicInfo) -> ! {
    say("panic");
    if let Some(at) = info.location() {
        field(at.line())
    }
    byte(10);
    exit(5)
}
#[no_mangle]
pub extern "C" fn rust_eh_personality() -> ! {
    exit(7)
}

// Each kernel owns its own allocator, root and page tables. The first
// 16 MiB remain identity mapped. The live task page sits at VA 16 MiB.
fn allocate() -> u32 {
    let bits = BASE + 0x17000;
    let used = load(bits);
    for j in 0..16 {
        let i = if B { 15 - j } else { j };
        if used & (1 << i) == 0 {
            store(bits, used | (1 << i));
            let page = BASE + 0x20000 + 4096 * i;
            wipe(page, 4096);
            return page;
        }
    }
    panic!()
}
fn memory() -> u32 {
    let page = allocate();
    wipe(PD, 0x6000);
    for i in 0..4 {
        if B {
            store(PD + i * 4, (i << 22) | 0x83);
        } else {
            let table = PD + 4096 * (i + 1);
            for j in 0..1024 {
                store(table + j * 4, (i << 22) | (j << 12) | 3)
            }
            store(PD + i * 4, table | 3);
        }
    }
    let window = PD + 0x5000;
    store(PD + 16, window | 3);
    store(window, page | 3);
    unsafe {
        let mut ctrl: u32;
        asm!("mov {}, cr4",out(reg) ctrl,options(nostack));
        if B {
            asm!("mov cr4, {}",in(reg)ctrl|0x10,options(nostack))
        }
        asm!("mov cr3, {}",in(reg)PD,options(nostack));
        if !B {
            asm!("mov cr4, {}",in(reg)ctrl&!0x10,options(nostack))
        }
        asm!("mov {}, cr0",out(reg) ctrl,options(nostack));
        asm!("mov cr0, {}",in(reg)ctrl|0x80010000,options(nostack));
    }
    store(LIVE, 0x53746174);
    assert_eq!(load(page), 0x53746174);
    page
}

// The test device is a disposable, dedicated primary master. Limit all
// data commands to eight sectors. There are no pending requests at transfer.
fn delay() {
    for _ in 0..4 {
        let _ = get(0x3f6);
    }
}
fn wait(data: bool) {
    // An IDE operation can outlast a million polls under TCG on a busy runner.
    for _ in 0..10000000 {
        let st = get(0x1f7);
        if st & 0x80 == 0 {
            assert_eq!(st & 0x21, 0);
            if (st & 8 != 0) == data {
                return;
            }
        }
    }
    say("ide-timeout");
    field(data as u32);
    field(get(0x1f7) as u32);
    byte(10);
    panic!()
}
fn pio(v: u32, send: bool) {
    unsafe {
        let port = 0x1f0u16;
        if B {
            if send {
                asm!("out dx, eax",in("dx")port,in("eax")v,options(nostack))
            } else {
                let x: u32;
                asm!("in eax, dx",in("dx")port,out("eax")x,options(nostack));
                assert_eq!(x, v);
            }
        } else {
            for part in [v as u16, (v >> 16) as u16] {
                if send {
                    asm!("out dx, ax",in("dx")port,in("ax")part,options(nostack))
                } else {
                    let x: u16;
                    asm!("in ax, dx",in("dx")port,out("ax")x,options(nostack));
                    assert_eq!(x, part);
                }
            }
        }
    }
}
fn transfer(s: &[u32; 9], request: u32, first: u32, len: u32, send: bool) -> u32 {
    assert!(first < 8 && (1..=2).contains(&len));
    let mut j = 0;
    let mut commands = 0;
    while j < len {
        let sector = (first + j) % 8;
        let n = if B { (len - j).min(8 - sector) } else { 1 };
        put(0x1f6, 0xe0);
        delay();
        wait(false);
        put(0x1f2, n as u8);
        put(0x1f3, 8 + sector as u8);
        put(0x1f4, 0);
        put(0x1f5, 0);
        put(0x1f7, if send { 0x30 } else { 0x20 });
        delay();
        for lba in sector..sector + n {
            wait(true);
            let pattern = s[0].wrapping_mul(0x01010101)
                ^ s[6]
                ^ s[8]
                ^ request
                ^ lba.wrapping_mul(0x9e3779b9);
            for i in 0..128 {
                pio(pattern.rotate_left(i & 31) ^ i, send)
            }
            delay();
        }
        wait(false);
        if send {
            put(0x1f7, 0xe7);
            delay();
            wait(false)
        }
        j += n;
        commands += 1;
    }
    commands
}

fn persist(s: &[u32; 9], raw: usize) {
    for (j, v) in s.iter().enumerate() {
        store(LIVE + 4 * j as u32, *v)
    }
    store(LIVE + 36, raw as u32);
}
fn snapshot(addr: u32) -> [u32; 9] {
    core::array::from_fn(|j| load(addr + 4 * j as u32))
}
fn check(s: &[u32; 9], code: u32) -> u32 {
    s.iter().fold(MAGIC ^ code, |c, w| c.rotate_left(3) ^ w)
}

// At generation g (1..100) exactly 10g additions and XORs have run.
// The next operation is subtraction. One compile-time prefix table
// recovers r3 without replaying either task or accessing disk history.
const fn xor_table() -> [u32; 101] {
    let mut tab = [0; 101];
    let mut n = 1;
    let mut acc = 0;
    let mut history = 0;
    while n <= 1000 {
        acc += 1001 - n as u32;
        history ^= acc;
        if n % 10 == 0 {
            tab[n / 10] = history
        }
        n += 1;
    }
    tab
}
const PREFIX: [u32; 101] = xor_table();
fn restore(g: u32, stream: u32) -> [u32; 9] {
    assert!((1..COUNT).contains(&g));
    let n = 10 * g;
    [
        g,
        40 * g,
        4,
        0,
        1001 - n,
        1,
        n * (2001 - n) / 2,
        PREFIX[g as usize],
        stream,
    ]
}

fn receive() -> Option<([u32; 9], usize)> {
    let (s, code, offset) = if cfg!(compact) {
        let head = load(MAIL);
        let g = head >> 3;
        if !(1..COUNT).contains(&g) {
            return None;
        }
        (restore(g, load(MAIL + 4)), head & 7, 8)
    } else {
        (snapshot(MAIL), load(MAIL + 36), 40)
    };
    if load(MAIL + offset + 4) != MAGIC
        || check(&s, code) != load(MAIL + offset)
        || !(1..COUNT).contains(&s[0])
    {
        return None;
    }
    Some((s, rotor::decode(code as usize)?))
}

fn handoff(request: u32, cmd: u32) -> ! {
    let mut s = snapshot(LIVE);
    let code = rotor::encode(load(LIVE + 36) as usize).unwrap() as u32;
    // Separate negative-control builds perturb the sender before sealing.
    // Both alternative reports are individually reachable at generation 1.
    if cfg!(wrongword) {
        s[8] ^= 1 << 31;
    }
    let code = if cfg!(wrongcursor) {
        assert_eq!(code, 1);
        2
    } else {
        code
    };
    let dest = OTHER + CODE;
    wipe(OTHER, SLOT);
    // A installs forward, then encodes. B stages the frame first and
    // installs backward. Tagged formats publish the tag last. The shield
    // format authorizes consumption only by the final jump.
    let offset = if cfg!(compact) { 8 } else { 40 };
    let mut staged = false;
    let mut stage = || {
        if cfg!(shield) {
            shield::stage(dest, &s, code);
            return;
        }
        if cfg!(residual) {
            staged = residual::stage(dest, request, cmd);
            return;
        }
        if cfg!(compact) {
            for (j, v) in restore(s[0], load(LIVE + 32)).iter().enumerate() {
                assert_eq!(*v, load(LIVE + 4 * j as u32))
            }
            store(dest, (s[0] << 3) | code);
            store(dest + 4, s[8]);
        } else {
            for (j, v) in s.iter().enumerate() {
                store(dest + 4 * j as u32, *v)
            }
            store(dest + 36, code);
        }
        store(dest + offset, check(&s, code) ^ (cfg!(fault) as u32));
    };
    if B {
        stage()
    }
    for k in (0..CODE).step_by(4) {
        let j = if B { CODE - 4 - k } else { k };
        store(OTHER + j, load(TARGET_IMAGE + j));
    }
    if !B {
        stage()
    }
    for j in (0..CODE).step_by(4) {
        assert_eq!(load(OTHER + j), load(TARGET_IMAGE + j))
    }
    if cfg!(dense) {
        if staged {
            packed::publish(cmd);
        }
    } else if cfg!(residual) {
        store(dest + 8, residual::TAG);
    } else if !cfg!(shield) {
        store(dest + offset + 4, MAGIC);
    }
    unsafe { asm!("jmp {}",in(reg) OTHER+4096,in("eax")BASE,options(noreturn)) }
}

#[no_mangle]
pub extern "C" fn start(origin: u32) -> ! {
    uart();
    assert!(origin == BOOT || origin == OTHER);
    if origin == BOOT {
        wipe(MAIL, 0x30000)
    }
    let page = memory();
    if origin == BOOT {
        if cfg!(shield) {
            wipe(residual::PRIOR, 16);
        }
        if cfg!(dense) {
            packed::init();
            if cfg!(recycle) {
                packed::exercise();
            }
        }
        persist(&model::START, rotor::decode(rotor::START_CODE).unwrap());
    } else {
        let result = if cfg!(shield) {
            wipe(OTHER, SLOT);
            shield::recover()
        } else if cfg!(residual) {
            wipe(OTHER, SLOT);
            residual::recover()
        } else {
            receive()
        };
        if let Some((s, raw)) = result {
            persist(&s, raw);
        } else {
            say("reject");
            field(B as u32);
            byte(10);
            exit(17)
        }
    }
    wipe(MAIL, 4096);
    if origin == BOOT || !(cfg!(residual) || cfg!(shield)) {
        wipe(OTHER, SLOT);
    }
    loop {
        let mut s = snapshot(LIVE);
        let raw = load(LIVE + 36) as usize;
        let code = rotor::encode(raw).unwrap();
        if cfg!(residual) {
            residual::save(&s, code as u32);
        }
        say("ready");
        field(B as u32);
        field(s[0]);
        field(s[8]);
        field(code as u32);
        field(page);
        field(PD);
        byte(10);
        let request = input(8);
        let cmd = input(1);
        assert!(cmd < 2);
        let (next, first) = rotor::step(raw, cmd as usize).unwrap();
        assert_eq!((next, first), model::advance(raw, cmd as usize));
        assert_eq!(
            rotor::step_code(code, cmd as usize),
            Some((next / 2, first))
        );
        model::dispatch(&mut s, request, B);
        let writes = transfer(&s, request, first as u32, 1 + cmd, true);
        let reads = transfer(&s, request, first as u32, 1 + cmd, false);
        persist(&s, next);
        say("done");
        for v in s {
            field(v)
        }
        field(first as u32);
        field(rotor::encode(next).unwrap() as u32);
        field(writes);
        field(reads);
        byte(10);
        if s[0] == COUNT {
            assert_eq!((s[1], s[3], s[6]), (4003, 1, 500500));
            assert_eq!(input(1), 15);
            exit(16)
        }
        if !cfg!(steady) {
            if cfg!(spoiled) {
                transfer(&s, request ^ 1, first as u32, 1, true);
            }
            if cfg!(dirty) {
                store(residual::PRIOR + 8, 0xa5a5a5a4);
            }
            handoff(request, cmd)
        }
    }
}
