//go:build linux && amd64

package main

import (
	"bytes"
	"crypto/sha256"
	"fmt"
	ccm "github.com/freecomputation/theseus-ccm"
	"os"
	"runtime"
	"syscall"
	"unsafe"
)

type segment struct {
	src                 *byte
	size, dst, capacity uintptr
}

func section(data []byte, addr uintptr) segment {
	n := uintptr(len(data))
	return segment{&data[0], n, addr, (n + 4095) &^ 4095}
}
func release() string { return string(bytes.TrimSpace(read("/proc/sys/kernel/osrelease"))) }
func run(p ccm.Program, b []byte) {
	check(os.Getpid() == 1 && bytes.Contains(read("/proc/cmdline"), []byte("theseus.disposable=bridge")))
	id := [16]byte(read("/nonce"))
	s, e := p.Advance(p.Start(id), 777)
	must(e)
	state := s.Snapshot()
	fmt.Printf("bridge-state linux %x\n", state)
	// Place the already relocated NetBSD image in low memory. The
	// freestanding kernel and its incoming record live well above it.
	image := read("/netbsd.raw")
	core := read("/theseus.bin")
	check(len(core) < 65536 && len(image) == 24<<20)
	input := append(state[:], b...)
	input = append(input, make([]byte, 33)...)
	var frame []byte
	if _, err := os.Stat("/chunk"); err == nil {
		frame = native(nil)
		input[164] = 1
		h := sha256.Sum256(frame)
		copy(input[165:], h[:])
	}
	if _, err := os.Stat("/tcp"); err == nil {
		saved, h := report(1, nil, make([]byte, 32), state[:])
		input = append(input, saved...)
		input = append(input, h[:]...)
	} else {
		input = append(input, make([]byte, 87)...)
	}
	if _, err := os.Stat("/corrupt"); err == nil {
		input[95] ^= 1
		fmt.Println("bridge-test corrupt")
	}
	seg := []segment{section(image, 2<<20), section(core, 96<<20), section(input, 98<<20)}
	seg[1].capacity = 65536 // include the freestanding kernel's zeroed bss
	if frame != nil {
		seg = append(seg, section(frame, 100<<20))
	}
	_, _, errno := syscall.Syscall6(syscall.SYS_KEXEC_LOAD, 96<<20, uintptr(len(seg)), uintptr(unsafe.Pointer(&seg[0])), 0, 0, 0)
	runtime.KeepAlive(seg)
	if errno != 0 {
		panic(errno)
	}
	fmt.Println("bridge-linux kexec")
	must(syscall.Reboot(syscall.LINUX_REBOOT_CMD_KEXEC))
}
