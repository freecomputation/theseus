//go:build linux && amd64

// Peer for the theseus trial. Linux owns all TCP state. The serial adapter
// only moves IP packets and knows nothing about the application protocol.
package main

import (
	"bufio"
	"crypto/rand"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"os/exec"
	"strconv"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

// A newly opened, unattached tun fd cannot be registered with the Go
// network poller. Use blocking operations on the packet device.
type tunnel int

func (fd tunnel) Read(b []byte) (int, error) {
	for {
		n, e := syscall.Read(int(fd), b)
		if e == syscall.EINTR {
			continue
		}
		if e != nil {
			return 0, e
		}
		return n, nil
	}
}
func (fd tunnel) Write(b []byte) (int, error) {
	for {
		n, e := syscall.Write(int(fd), b)
		if e == syscall.EINTR {
			continue
		}
		if e != nil {
			return 0, e
		}
		if n != len(b) {
			return n, io.ErrShortWrite
		}
		return n, nil
	}
}

func link(w *traffic) error {
	fd, err := syscall.Open("/dev/net/tun", syscall.O_RDWR|syscall.O_CLOEXEC, 0)
	tun := observed{tunnel(fd), w}
	if err != nil {
		return err
	}
	var req struct {
		Name  [16]byte
		Flags uint16
		Pad   [22]byte
	}
	copy(req.Name[:], "peer0")
	req.Flags = syscall.IFF_TUN | syscall.IFF_NO_PI | syscall.IFF_TUN_EXCL
	_, _, errno := syscall.Syscall(syscall.SYS_IOCTL, uintptr(fd), syscall.TUNSETIFF, uintptr(unsafe.Pointer(&req)))
	if errno != 0 {
		return errno
	}
	for _, args := range [][]string{
		{"ip", "addr", "add", "192.0.2.2/30", "dev", "peer0"},
		{"ip", "link", "set", "peer0", "mtu", strconv.Itoa(mtu), "up"},
	} {
		if b, e := exec.Command("/bin/busybox", args...).CombinedOutput(); e != nil {
			return fmt.Errorf("%v: %w %s", args, e, b)
		}
	}
	serial, err := os.OpenFile("/dev/ttyS1", os.O_RDWR|syscall.O_NOCTTY, 0)
	if err != nil {
		return err
	}
	go func() { fatal(transmit(tun, serial)) }()
	go func() { fatal(receive(serial, tun)) }()
	return nil
}

func challenge(w io.Writer, prefix string) error {
	var nonce [16]byte
	if _, err := rand.Read(nonce[:]); err != nil {
		return err
	}
	line := fmt.Sprintf("%s %x\n", prefix, nonce)
	if _, err := io.WriteString(w, line); err != nil {
		return err
	}
	fmt.Print("witness-tx ", line)
	return nil
}

func check(line string, gen int, osName string) error {
	prefix := fmt.Sprintf("%d %s ", gen, osName)
	if !strings.HasPrefix(line, prefix) || len(line) != len(prefix)+65 || !strings.HasSuffix(line, "\n") {
		return fmt.Errorf("expected generation %d on %s, got %q", gen, osName, line)
	}
	digest := line[len(prefix) : len(line)-1]
	_, err := hex.DecodeString(digest)
	if err != nil || strings.ToLower(digest) != digest {
		return errors.New("bad report digest")
	}
	return nil
}

// Do not declare success merely because Linux buffered the final ack.
func drained(c *net.TCPConn) error {
	raw, err := c.SyscallConn()
	if err != nil {
		return err
	}
	limit := time.Now().Add(30 * time.Second)
	for time.Now().Before(limit) {
		var pending int32
		var errno syscall.Errno
		err = raw.Control(func(fd uintptr) {
			_, _, errno = syscall.Syscall(syscall.SYS_IOCTL, fd, syscall.TIOCOUTQ, uintptr(unsafe.Pointer(&pending)))
		})
		if err != nil {
			return err
		}
		if errno != 0 {
			return errno
		}
		if pending == 0 {
			return nil
		}
		time.Sleep(10 * time.Millisecond)
	}
	return errors.New("unacknowledged client payload")
}

func run() error {
	var wire traffic
	if err := link(&wire); err != nil {
		return err
	}
	fmt.Println("witness-ready")
	cmd, err := bufio.NewReader(os.Stdin).ReadString('\n')
	if err != nil {
		return err
	}
	order := []string{"linux", "netbsd"}
	switch strings.TrimSpace(cmd) {
	case "start", "start linux":
	case "start host":
		order = []string{"alpha", "beta"}
	case "start netbsd":
		order[0], order[1] = order[1], order[0]
	default:
		return errors.New("expected start")
	}
	local := &net.TCPAddr{IP: net.IPv4(192, 0, 2, 2)}
	remote := &net.TCPAddr{IP: net.IPv4(192, 0, 2, 1), Port: 9070}
	c, err := net.DialTCP("tcp4", local, remote)
	if err != nil {
		return err
	}
	fmt.Println("witness-connected", c.LocalAddr(), c.RemoteAddr())
	if err = challenge(c, "hello"); err != nil {
		return err
	}
	in := bufio.NewReaderSize(c, 256)
	for gen := 1; gen <= 6; gen++ {
		if err = c.SetDeadline(time.Now().Add(5 * time.Minute)); err != nil {
			return err
		}
		line, err := in.ReadSlice('\n')
		if err != nil {
			return err
		}
		if err = check(string(line), gen, order[(gen-1)%2]); err != nil {
			return err
		}
		fmt.Print("witness-rx ", string(line))
		if err = challenge(c, fmt.Sprintf("ack %d", gen)); err != nil {
			return err
		}
	}
	if err = drained(c); err != nil {
		return err
	}
	if err = c.SetReadDeadline(time.Now().Add(400 * time.Millisecond)); err != nil {
		return err
	}
	if _, err = in.ReadByte(); !errors.Is(err, os.ErrDeadlineExceeded) {
		return fmt.Errorf("unexpected data or close after sixth report (%v)", err)
	}
	line, err := wire.summary()
	fmt.Println(line)
	if err != nil {
		return err
	}
	fmt.Println("witness-pass 6")
	// Keep the connection open for the host to inspect the final reports.
	for {
		time.Sleep(time.Minute)
		_ = c.LocalAddr()
	}
}

func fatal(err error) {
	fmt.Println("witness-error", err)
	for {
		time.Sleep(time.Minute)
	}
}

func main() {
	if os.Getenv("THESEUS_WITNESS") != "isolated" || os.Getpid() != 1 {
		panic("isolated guest init only")
	}
	fatal(run())
}
