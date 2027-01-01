// Milestone 24. Shared, allocation-free transitions for the two-task guest.
// Dispatch only at committed boundaries, once per generation.

/// Generation, instruction count, PC, halt, r0..r3 and rolling stream.
pub const START: [u32; 9] = [0; 9];

fn ccm(task: &mut [u32], count: u32) {
    // The seven instructions of the bounded sum task from repeat/guest.rs.
    for i in 0..count {
        assert_eq!(task[2], 0);
        task[0] += 1;
        match task[1] {
            0 => task[3] = 1000,
            1 => task[4] = 1,
            2 => task[5] += task[3],
            3 => task[6] ^= task[5],
            4 => task[3] -= task[4],
            5 if task[3] != 0 => {
                task[1] = 2;
                continue;
            }
            5 => (),
            6 => {
                assert_eq!(i + 1, count);
                task[2] = 1;
                break;
            }
            _ => panic!(),
        }
        task[1] += 1;
    }
}

fn stream(word: &mut u32, input: u32, generation: u32) {
    *word = word.rotate_left(5) ^ input.wrapping_add(generation);
}

/// Run both tasks with no intermediate observation. The caller supplies the
/// next external input and chooses one of the two legal scheduling orders.
pub fn dispatch(s: &mut [u32; 9], input: u32, reverse: bool) {
    let g = s[0];
    assert!(g <= 100);
    let count = if g < 100 { 40 } else { 3 };
    let (task, other) = s[1..].split_at_mut(7);
    if reverse {
        stream(&mut other[0], input, g);
        ccm(task, count);
    } else {
        ccm(task, count);
        stream(&mut other[0], input, g);
    }
    s[0] = g + 1;
}

/// Reference device transition. Return (new raw state, first sector).
/// Apply the new state only after the I/O succeeds.
pub fn advance(raw: usize, command: usize) -> (usize, usize) {
    assert!(raw < 16 && command < 2);
    let sector = raw / 2;
    let next = (sector + 1 + command) % 8;
    (2 * next + command, sector)
}
