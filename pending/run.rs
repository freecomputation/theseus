//! Independent controller and byte-level oracle for experiment 22.
#![forbid(unsafe_code)]

use std::env;
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

const S: usize = 512;
const N: usize = 8 * S;

// The reference payload stays here. Neither the fixture selector nor
// the final readback expectation is supplied to a recovering process.
fn payload(bit: u8) -> Vec<u8> {
    let mut p: Vec<u8> = (0..N)
        .map(|i| (1 + (i * 73 + i / 157 + i / S * 43 + 37) % 251) as u8)
        .collect();
    p[N - 1] = (p[N - 1] & !1) | bit;
    p
}

fn image(prefix: &[u8]) -> Vec<u8> {
    let mut data = vec![0; S + N + S];
    data[..S].fill(0xa6);
    data[S + N..].fill(0x6a);
    data[S..S + prefix.len()].copy_from_slice(prefix);
    data
}

struct Trial {
    helper: PathBuf,
    disk: PathBuf,
    cut: usize,
}

impl Trial {
    fn run(&self, mode: &str, body: &[u8], exit: i32) -> Vec<u8> {
        let mut child = Command::new(&self.helper)
            .env_clear()
            .arg(mode)
            .arg(self.cut.to_string())
            .arg(&self.disk)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .unwrap();
        child.stdin.take().unwrap().write_all(body).unwrap();
        let result = child.wait_with_output().unwrap();
        assert_eq!(result.status.code(), Some(exit), "{mode} at {}", self.cut);
        result.stdout
    }

    fn reset(&self) {
        fs::write(&self.disk, image(&[])).unwrap();
    }

    fn verify_disk(&self, prefix: &[u8]) {
        assert_eq!(
            fs::read(&self.disk).unwrap(),
            image(prefix),
            "disk, extent or guard mismatch"
        );
    }

    fn prepare(&self, input: &[u8]) -> Vec<u8> {
        self.reset();
        let suffix = self.run("prepare", input, 0);
        self.verify_disk(&input[..self.cut]);
        assert_eq!(suffix, &input[self.cut..]);
        suffix
    }

    fn invalid(&self, input: &[u8], message: &[u8]) {
        assert!(self.run("resume", message, 64).is_empty());
        self.verify_disk(&input[..self.cut]);
    }

    fn report(&self, mode: &str, bit: u8, count: usize, read: &[u8], expected: &[u8]) {
        assert_eq!(read.len(), N);
        self.verify_disk(read);
        let differences: u32 = read
            .iter()
            .zip(expected)
            .map(|(a, b)| (a ^ b).count_ones())
            .sum();
        println!(
            "{},{mode},{bit},{count},{},{differences}",
            self.cut,
            read[N - 1]
        );
    }
}

fn main() {
    let mut args = env::args_os().skip(1);
    let helper = PathBuf::from(args.next().unwrap());
    let dir = PathBuf::from(args.next().unwrap());
    let disk = Path::new(&dir).join("disk");
    assert!(args.next().is_none() && !disk.exists());
    println!("cut,mode,source_bit,payload_bytes,read_last_byte,wrong_bits");
    for cut in (S..N).step_by(S) {
        let t = Trial {
            helper: helper.clone(),
            disk: disk.clone(),
            cut,
        };
        let mut pair = None;
        for bit in 0..=1 {
            let original = payload(bit);
            t.reset();
            let reference = t.run("baseline", &original, 0);
            assert_eq!(reference, original);
            t.report("stock", bit, N, &reference, &original);

            let suffix = t.prepare(&original);
            t.invalid(&original, &suffix[..suffix.len() - 1]);
            let mut long = suffix.clone();
            long.push(0);
            t.invalid(&original, &long);
            let recovered = t.run("resume", &suffix, 0);
            assert_eq!(recovered, reference);
            t.report("compact", bit, suffix.len(), &recovered, &original);

            // New v1 and v2 processes for the lossy control. Erase one
            // bit while retaining the same length and all other bytes.
            let mut erased = t.prepare(&original);
            *erased.last_mut().unwrap() &= !1;
            let observed = t.run("resume", &erased, 0);
            assert_eq!(observed, payload(0));
            assert_eq!(observed == original, bit == 0);
            t.report("erase", bit, erased.len(), &observed, &original);
            let witness = (erased, observed);
            if let Some(first) = &pair {
                assert_eq!(first, &witness);
            } else {
                pair = Some(witness);
            }
        }
    }
}
