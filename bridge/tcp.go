//go:build (linux || netbsd) && amd64

package main

import (
	"crypto/sha256"
	"fmt"
	"runtime"

	"github.com/freecomputation/theseus/internal/wire"
)

// The report includes exactly one challenge from the existing peer.
// Return both the wire checkpoint and the digest needed by the next OS.
func report(gen int, saved, previous, snapshot []byte) ([]byte, [32]byte) {
	check(len(previous) == 32 && len(snapshot) == 136)
	c, err := wire.Open(saved)
	must(err)
	record := append([]byte("BRIDGET1"), previous...)
	record = append(record, snapshot...)
	digest := sha256.Sum256(append(record, c.Challenge()...))
	next, err := c.Report(gen, runtime.GOOS, fmt.Sprintf("%x", digest))
	must(err)
	must(c.Close())
	fmt.Printf("bridge-wire %s %x\n", runtime.GOOS, next)
	return next, digest
}
