//go:build netbsd && amd64

package main

import (
	"bytes"
	"crypto/sha256"
	"fmt"
	ccm "github.com/freecomputation/theseus-ccm"
	"io"
	"os"
	"syscall"
	"time"
)

func release() string { s, e := syscall.Sysctl("kern.osrelease"); must(e); return s }
func run(p ccm.Program, b []byte) {
	f, e := os.Open("/dev/rwd0d")
	must(e)
	sector := make([]byte, 512)
	_, e = io.ReadFull(f, sector)
	must(e)
	check(string(sector[:8]) == "BRIDGE01" && bytes.Equal(sector[144:172], b))
	s, e := p.Restore(sector[8:144])
	must(e)
	check(s.Steps() == 1554 && s.ID() == [16]byte(read("/nonce")))
	fmt.Printf("bridge-state received %x\n", s.Snapshot())
	if _, err := os.Stat("/chunk"); err == nil {
		check(sector[172] == 1)
		frame := make([]byte, frameSize)
		_, e = io.ReadFull(f, frame)
		must(e)
		check(sha256.Sum256(frame) == [32]byte(sector[173:205]))
		native(frame)
	} else {
		check(sector[172] == 0)
	}
	s, e = p.Advance(s, 100000)
	must(e)
	check(s.Halted())
	fmt.Printf("bridge-state netbsd %x\n", s.Snapshot())
	if _, err := os.Stat("/tcp"); err == nil {
		snapshot := s.Snapshot()
		report(3, sector[205:260], sector[260:292], snapshot[:])
	}
	fmt.Printf("bridge-pass steps=%d sum=%d\n", s.Steps(), s.Registers()[2])
	for {
		time.Sleep(time.Minute)
	}
}
