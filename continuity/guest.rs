// Only the profile and current row survive a command.
use super::*;
include!("tables.rs");
fn at(i: usize) -> usize { DATA[i] as usize }

pub fn run() -> ! {
    let mut current: Option<(usize,usize)> = None;
    say("THESEUS\n");
    loop {
        let mut answer = 65535;
        match input(1) {
            0 => {
                let p = input(2) as usize;
                if p < NUM { current=Some((5*p,at(5*p))); answer=0; }
            }
            1 => {
                let a = input(2) as usize;
                if let Some((h,q)) = current {
                    let stride = at(h+1);
                    if 2*a+2 < stride {
                        let j=at(h+2)+q*stride+1+2*a;
                        current=Some((h,at(j)));
                        answer=at(j+1);
                    }
                }
            }
            2 => {
                if let Some((h,q)) = current.take() {
                    answer=at(at(h+2)+q*at(h+1));
                }
            }
            3 => {
                let p=input(2) as usize;
                let r=input(2) as usize;
                let z=input(2) as usize;
                let k=input(2) as usize;
                if p<NUM {
                    let h=p*5;
                    for i in 0..at(h+4) {
                        let j=at(h+3)+i*4;
                        if at(j)==r && at(j+1)==z && at(j+2)==k {
                            current=Some((h,at(j+3)));
                            answer=0;
                            break;
                        }
                    }
                }
            }
            _ => {}
        }
        if answer==65535 {
            current=None;
            say("INVALID\n");
        } else { say("R"); field(answer as u32); byte(10); }
    }
}
