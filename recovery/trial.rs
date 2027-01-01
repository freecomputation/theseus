//! Run on a fresh temporary file only. The parent compares full images,
//! reads and syscall offsets. The successor sees no oracle or cursor.
#![forbid(unsafe_code)]
mod record;
use record::{Mode, K, MODES, N, S};
use std::io::{Read, Write};
use std::process::{Command, Stdio};
use std::{env, fs};

fn invoke(cmd: &mut Command, input: &[u8]) -> Vec<u8> {
    let mut child = cmd
        .env_clear()
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    child.stdin.take().unwrap().write_all(input).unwrap();
    let out = child.wait_with_output().unwrap();
    assert!(out.status.success(), "child status {:?}", out.status);
    out.stdout
}

fn successor(name: &str) {
    let mode = MODES
        .into_iter()
        .find(|x| format!("{x:?}") == name)
        .unwrap();
    let mut record = Vec::new();
    std::io::stdin()
        .take((K + 2) as u64)
        .read_to_end(&mut record)
        .unwrap();
    let (cut, suffix) = mode.decode(&record).expect("invalid record");
    let read = invoke(
        Command::new("./bridge").args(["resume", &cut.to_string(), "disk"]),
        &suffix,
    );
    std::io::stdout().write_all(&read).unwrap();
}

fn image(prefix: &[u8]) -> Vec<u8> {
    let mut v = vec![0; N + 2 * S];
    v[..S].fill(0xa6);
    v[S + N..].fill(0x6a);
    v[S..S + prefix.len()].copy_from_slice(prefix);
    v
}

fn fixture(name: &str, cut: usize) -> Vec<u8> {
    let mut v: Vec<_> = (0..N).map(|i| (i * 73 + i / 257 + 31) as u8).collect();
    match name {
        "zero" => v.fill(0),
        "shared" => v[..N - S].fill(0),
        "hidden" => v[..cut].fill(0),
        "pattern" => (),
        _ => panic!(),
    }
    v
}

fn writes() -> Vec<(usize, usize)> {
    let trace = fs::read_to_string("writes").unwrap();
    let mut out = vec![];
    for line in trace.lines().filter(|s| !s.trim().is_empty()) {
        // strace can report an unnamed thread detach at Go process exit,
        // even when tracing only pwrite64. Never ignore a named write.
        if line.ends_with("???( <detached ...>") && !line.contains("pwrite64") {
            continue;
        }
        let (left, right) = line
            .split_once(')')
            .unwrap_or_else(|| panic!("incomplete call {line:?}"));
        let right = right
            .trim_start()
            .strip_prefix('=')
            .unwrap_or_else(|| panic!("missing return {line:?}"));
        assert!(left.contains("pwrite64("));
        let mut fields = left.rsplit(", ");
        let off: usize = fields.next().unwrap().parse().unwrap();
        let size: usize = fields.next().unwrap().parse().unwrap();
        assert_eq!(right.trim().parse::<usize>().unwrap(), size);
        out.push((off - S, size));
    }
    out
}

fn trial(case: &str, cut: usize, mode: Mode, substitute: bool) {
    let input = fixture(case, cut);
    fs::write("disk", image(&[])).unwrap();
    let suffix = invoke(
        Command::new("./bridge").args(["prepare", &cut.to_string(), "disk"]),
        &input,
    );
    assert_eq!(suffix, &input[cut..]);
    let disk = fs::read("disk").unwrap();
    assert_eq!(disk, image(&input[..cut]));
    let mut tail = disk[2 * S..S + cut].to_vec();
    tail.extend_from_slice(&suffix);
    let frame = mode.encode(&tail, if substitute { S } else { cut });
    let read = invoke(
        Command::new("strace").args([
            "-f",
            "-qq",
            "-a",
            "0",
            "-s",
            "0",
            "-e",
            "trace=pwrite64",
            "-e",
            "signal=none",
            "-o",
            "writes",
            "./trial",
            "decode",
            &format!("{mode:?}"),
        ]),
        &frame,
    );
    assert_eq!(read, input);
    assert_eq!(fs::read("disk").unwrap(), image(&input));
    let observed = writes();
    let start = if mode == Mode::Replay || substitute {
        S
    } else {
        cut
    };
    let expected: Vec<_> = (start..N)
        .step_by(2 * S)
        .map(|off| (off, (N - off).min(2 * S)))
        .collect();
    assert_eq!(observed, expected);
    let first = observed[0].0;
    if substitute {
        assert_ne!(first, cut)
    }
    let label = if substitute {
        "Substitute".to_owned()
    } else {
        format!("{mode:?}")
    };
    let trace = observed
        .iter()
        .map(|(off, n)| format!("{off}+{n}"))
        .collect::<Vec<_>>()
        .join("|");
    println!(
        "{case},{label},{cut},{},{},{first},{},equal,{trace}",
        mode.bits(),
        frame.len(),
        cut - first
    );
}

fn main() {
    let args: Vec<_> = env::args().collect();
    if args.len() == 3 && args[1] == "decode" {
        return successor(&args[2]);
    }
    assert!(args.len() == 2 && args[1] == "test" && !std::path::Path::new("disk").exists());
    println!("fixture,mode,cut,bits,bytes,first_write,replayed,readback,writes");
    for case in ["zero", "shared", "hidden", "pattern"] {
        for cut in (S..N).step_by(S) {
            for m in MODES {
                trial(case, cut, m, false)
            }
            if case == "shared" && cut > S {
                trial(case, cut, Mode::Marker, true)
            }
        }
    }
}
