//go:build linux && amd64

// PID 1 for an isolated two-core QEMU trial. Only CPU 0 belongs to Linux.
package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/binary"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"
	"sync/atomic"
	"syscall"
	"unsafe"

	ccm "github.com/freecomputation/theseus-ccm"
	"github.com/freecomputation/theseus/internal/wire"
)

func must(err error) {
	if err != nil {
		panic(err)
	}
}

func check(ok bool, what string) {
	if !ok {
		panic("retirecpu: " + what)
	}
}

func read(path string) []byte {
	b, err := os.ReadFile(path)
	must(err)
	return b
}

func text(path string) string { return strings.TrimSpace(string(read(path))) }

func enabled(path string) bool {
	_, err := os.Stat(path)
	if os.IsNotExist(err) {
		return false
	}
	must(err)
	return true
}

func cpuid(leaf uint32) (a, b, c, d uint32)

// Refuse to touch PCI resources outside the disposable, TCG-only fixture.
func guard() {
	check(os.Getpid() == 1 && os.Getenv("THESEUS_RETIRECPU") == "disposable", "expected guest init")
	args := strings.Fields(text("/proc/cmdline"))
	check(slices.Contains(args, "theseus.disposable=retirecpu"), "missing disposable marker")
	check(text("/sys/devices/system/cpu/online") == "0", "linux must own only cpu 0")
	_, topology, flags, _ := cpuid(1)
	var apic uint32
	if slices.Contains(args, "theseus.ap=1") {
		apic = 1
	}
	check(flags&(1<<31) != 0 && topology>>24 == apic && byte(topology>>16) == 2, fmt.Sprintf("unexpected cpu topology %08x", topology))
	_, b, c, d := cpuid(0x40000000)
	vendor := [3]uint32{b, c, d}
	check(vendor == [3]uint32{0x54474354, 0x43544743, 0x47435447}, fmt.Sprintf("expected tcg, got %x", vendor))
}

func mailbox() []byte {
	devices, err := filepath.Glob("/sys/bus/pci/devices/*")
	must(err)
	var path string
	for _, device := range devices {
		if text(device+"/vendor") == "0x1af4" && text(device+"/device") == "0x1110" {
			check(path == "", "multiple ivshmem devices")
			path = device
		}
	}
	check(path != "", "no ivshmem device")
	if text(path+"/enable") == "0" {
		ctl, e := os.OpenFile(path+"/enable", os.O_WRONLY, 0)
		must(e)
		_, e = ctl.WriteString("1\n")
		must(e)
		must(ctl.Close())
	}
	f, err := os.OpenFile(path+"/resource2", os.O_RDWR, 0)
	must(err)
	size, err := f.Stat()
	must(err)
	check(size.Size() == 1<<20, "expected a 1 MiB BAR2")
	bar, err := syscall.Mmap(int(f.Fd()), 0, 1<<20, syscall.PROT_READ|syscall.PROT_WRITE, syscall.MAP_SHARED)
	must(err)
	must(f.Close())
	check(bytes.Equal(bar[:512], make([]byte, 512)), "occupied mailbox")
	return bar
}

// Suspend the pinned NetBSD utility at its first in-buffer checkpoint.
func native() []byte {
	const fixture = "0fb0aac2abeff0d01dfc65dc632ed2b17525c817e540b012b9d304502a5ed063"
	check(fmt.Sprintf("%x", sha256.Sum256(read("/cksum"))) == fixture, "cksum fixture")
	chunk := read("/chunk")
	check(len(chunk) == 32768, "chunk size")
	before, err := os.CreateTemp("/tmp", "in")
	must(err)
	defer before.Close()
	after, err := os.CreateTemp("/tmp", "out")
	must(err)
	defer after.Close()
	app, err := os.Open("/cksum")
	must(err)
	defer app.Close()
	cmd := exec.Command("/runtime")
	cmd.ExtraFiles = []*os.File{before, after, app}
	cmd.Stdin = bytes.NewReader(chunk)
	out, err := cmd.Output()
	var exit *exec.ExitError
	check(errors.As(err, &exit) && exit.ExitCode() == 75 && len(out) == 0, "native preemption")
	frame := read(after.Name())
	check(len(frame) == 512<<10 && binary.LittleEndian.Uint64(frame[104:]) == 0x602a9f, "native pc")
	return frame
}

func report(header []byte) {
	fmt.Println("retirecpu-tcp ready")
	c, err := wire.Open(nil)
	must(err)
	record := append([]byte("BRIDGET1"), make([]byte, 32)...)
	record = append(record, header[8:144]...)
	digest := sha256.Sum256(append(record, c.Challenge()...))
	conn, err := c.Report(1, "linux", fmt.Sprintf("%x", digest))
	must(err)
	must(c.Close())
	check(len(conn) == 55, "tcp checkpoint")
	copy(header[205:260], conn)
	copy(header[260:292], digest[:])
	header[292] = 1
	fmt.Printf("retirecpu-wire linux %x\n", conn)
}

func main() {
	guard()
	fmt.Printf("retirecpu-release linux %s\n", text("/proc/sys/kernel/osrelease"))
	bar := mailbox()
	code, id := read("/program"), read("/nonce")
	check(len(code) == 28 && len(id) == 16, "trial input")
	p, err := ccm.Decode(code)
	must(err)
	s, err := p.Advance(p.Start([16]byte(id)), 777)
	must(err)
	check(s.Steps() == 777 && !s.Halted(), "ccm checkpoint")
	state := s.Snapshot()
	fmt.Printf("retirecpu-state linux %x\n", state)
	var header [512]byte
	copy(header[8:144], state[:])
	copy(header[144:172], code)
	if enabled("/chunk") {
		frame := native()
		digest := sha256.Sum256(frame)
		header[172] = 1
		copy(header[173:205], digest[:])
		copy(bar[4096:], frame)
		fmt.Printf("retirecpu-cksum linux pc=602a9f sha256=%x\n", digest)
	}
	if enabled("/tcp") {
		report(header[:])
	}
	digest := sha256.Sum256(header[8:480])
	copy(header[480:], digest[:])
	if enabled("/reject") {
		header[103] ^= 1
		fmt.Println("retirecpu-damage header")
	}
	copy(bar[8:512], header[8:])
	// A single aligned amd64 atomic publication follows all shared data.
	atomic.StoreUint64((*uint64)(unsafe.Pointer(&bar[0])), binary.LittleEndian.Uint64([]byte("TCPU0001")))
	if enabled("/autonomous") {
		// The digest includes the fresh workload nonce. Fault cases are
		// chosen in the disposable image, before the machine starts.
		mode := text("/autonomous")
		if mode == "wrong-digest" {
			digest[0] ^= 1
		}
		if mode != "omit" {
			fmt.Printf("autonomous-release %x\n", digest)
		}
	}
	fmt.Println("retirecpu-halt linux")
	if enabled("/autonomous") {
		// Linux tcdrain: finish the tty writer before the kernel takes
		// the same UART for its synchronous shutdown printk.
		const tcsbrk = 0x5409
		_, _, err := syscall.Syscall(syscall.SYS_IOCTL, os.Stdout.Fd(), tcsbrk, 1)
		if err != 0 {
			panic(err)
		}
	}
	must(syscall.Reboot(syscall.LINUX_REBOOT_CMD_HALT))
	panic("unexpected halt return")
}
