# What can the successor recover from disk?

Free Computation · Theseus · Experiment 28

At generation 31, requests `c69d2ffc` and `469d2ffc` write exactly
the same 1,024 bytes to logical sectors 2 and 3. With the same prior
state and command, the first leaves stream `edbe8655`, the second
`6dbe8655`. The successor must report that difference before dispatch.
In fact **4,194,304** different requests fit that observation.

[Reference requests](exchange/results.csv) · [Residuals and witnesses](exchange/residual.csv) ·
[Decoder](exchange/residual.py) · [Go comparison](exchange/residual_test.go) ·
[Verification](https://github.com/freecomputation/theseus/actions/runs/53194520699)

## Recovery contract

Assume a trusted checkpoint one request behind. Both endpoints know the
previous generation, stream, cursor, and the new command bit. The receiver
can read the completed write before reporting. The request is any 32-bit
word. The fixture generator and request log are unavailable to the receiver.
We count additional fixed-width bits **for a given observation**. The
observation itself determines the width. We exclude storage of the checkpoint,
command, disk and any framing. The arithmetic task follows the deterministic
[exchange model](exchange/). The cursor follows from the command.

This changes the assumptions of the [42-bit bound](equivalence/).
That decoder lacks prior history and must distinguish live generations.
The experiment here measures recovery of one missing input. It does
not shrink the running guest's 16-byte frame.

## Exact count

Let g be the generation after the write, d = g − 1, x the missing input,
and R the previous stream rotated left by five. Work modulo 2³².
The new stream is R XOR (x + d). The first disk word is that stream
XOR x XOR a known function of generation, sum and sector. Removing
the known terms and R leaves

    y = x XOR (x + d).

Every other word is a known rotation and index adjustment of the
first. The second sector, when present, changes only the known sector
term. Thus all compatible requests give identical complete writes.
Untouched disk bytes agree when the prefix is held fixed.

Number bits from zero. Let c be the carry entering bit i, initially
zero. The observed bit is d[i] XOR c. It determines c at every bit.

* If d[i] equals c, the outgoing carry is c for either input bit.
  The input bit is free.
* Otherwise the outgoing carry equals x[i]. Below bit 31 the next
  observed bit determines it, forcing x[i].
* Bit 31 is always free because the final carry is discarded.

Reject inconsistent carries. For a reachable y, the free choices are
independent by induction on the bit position. If k positions are free,
exactly 2^k requests remain. Equivalently k is 32 minus the number of
set bits in the low 31 bits of y. Addition of d and XOR with R are
bijective, so all these requests produce distinct next stream reports.
Fewer than k fixed bits cannot distinguish them. Packing just the free
positions in ascending order attains k. Flipping the top input bit
always gives another compatible request with a different report.

## Measurements and limits

Across the 100 live cuts, the decoder recovered every input. Each cut
also passed a byte comparison with an alternate input and a different
stream. The observed widths ranged from 22 to 32 bits, totaling 2,749
versus 3,200 for raw inputs. At generation 1, d is zero and the disk
reveals nothing about x. A single fixed width covering all cuts still
requires 32 bits. The mean of 27.49 applies only to this trace.

The test enumerates all 87,380 (d, x) pairs at widths 1 through 8,
including checks for impossible observations. At 32 bits it compares
158 sector writes (80,896 bytes) with the original Go peer. The last
halt report has no successor and is excluded. This is a host replay.
The alternate inputs were evaluated in the model. No crash, torn write,
or physical device recovery was tested.

## Reproduction

From the repository root with Python 3 and Go, use a fresh directory.

```sh
set -eu
work=$(mktemp -d)
export SECTOR_TRACE="$work/sectors.bin"
go test exchange/verify.go exchange/residual_test.go
python3 exchange/residual.py "$SECTOR_TRACE" > "$work/out.csv"
cmp exchange/residual.csv "$work/out.csv"
```

Omitting the binary argument runs the enumeration and fixture checks
without the independent Go comparison. The CSV stores hexadecimal
values as text. The residual_bits column gives the logical width,
including leading zero bits. Each row is a separate recovery trial.
