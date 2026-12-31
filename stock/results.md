# milestone 8 · prebuilt utilities

tested [theseus 731665a](https://github.com/freecomputation/theseus/commit/731665aa54002cf473bb481ff3e2364cbe8adbbd)
on 2026-12-31 with linux 6.12.107+deb13-cloud-amd64 and netbsd 11.1
generic amd64. the build used gcc 14.2.0 and go 1.24.4. qemu 10.0.13
ran the guests under tcg. see the [test procedure](README.md) and
[fixture hashes](fixtures.sha256).

## two running guests

[paired trial log](paired.log)

| prebuilt file | first guest | final guest | vcpus each | transfers | observed output |
| --- | --- | --- | ---: | ---: | --- |
| wc | linux | netbsd | 1 | 5 | 6,886 lines, 23,779 words, 196,232 bytes |
| cksum | netbsd | linux | 2 | 5 | crc 1509495217, 196,232 bytes |

input bytes were randomized for each trial. wc had to keep track of
words spanning every handoff. cksum had to carry the running crc.
the controller compared output including whitespace with the result
of the direct netbsd invocation and an independent host calculation.
all ten transfers had 512 kib images with a word on the stack in the
expected utility code range. the two final 136-byte ccm snapshots
matched the continuous calculation.

a separate guest pair rejected changed input, a corrupted image and
mismatched checkpoint copies. the 8 mib fault disk was unchanged after
all three commands. the clean runs also rejected wrong owners, stale
parent digests and repeated grants.

## retiring each sender

[retirement log](retirement.log)

a second cksum job started on linux and ended on netbsd. six
successive qemu processes were forcibly stopped after successful
commits. each scratch disk was removed before the next guest booted.
the final output was crc 4276460153 over 196,232 bytes. this matched
the host calculation. all 136 final ccm bytes matched the continuous
run. the host controller retained the checkpoint and input commitments
throughout. the shutdown followed a verified guest acknowledgement,
so the experiment makes no claim about loss during a write.

## regression and limits

[zpipe regression log](zpipe.log)

ten local stock cases and twenty-five local zpipe cases passed.
the original zpipe vm tests ran in both directions, comparing each
compressed stream byte for byte with an uninterrupted run. ten
race-enabled runs covered the go frame and executable identity checks.

an early local trial exposed a larger stack requirement in wc. the
stock runtime now reserves 384 kib of its 512 kib image for stack.
the first direct reference also needed the standard library path in
the netbsd guest root. both changes are included in the tested build.

the guest logs omit host-specific build paths. these trials use a
trusted host and a custom compatibility runtime tailored to the two
pinned files. no guest executes the other kernel's libc, no application
is rebuilt, and no arbitrary instruction suspension is implied.
