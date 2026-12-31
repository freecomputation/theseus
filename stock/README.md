# milestone 8 · prebuilt application track

run the exact amd64 wc and cksum files from the netbsd 11.1 base set
on both linux and netbsd. preserve the active call chain across input
reads without rebuilding, relinking or editing the utilities.

## acceptance criteria

- pin the two files by sha256 and check that both guests use identical
  executable bytes. only the runtime may differ between systems.
- transfer each utility in both directions. keep the checkpoint, input
  and output receipts tied to the ccm generation. reject changed state.
- compare results with the original utilities run directly on netbsd
  and an independent host calculation. exercise boundaries inside words
  and checksum blocks. rerun the zpipe tests.

this track targets two specific executables with a small compatibility
runtime. it does not attempt general migration of arbitrary processes.
