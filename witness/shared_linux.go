//go:build linux && amd64

package main

import (
	"crypto/rand"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"os/exec"
	"strconv"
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

func fatal(err error) {
	fmt.Println("witness-error", err)
	for {
		time.Sleep(time.Minute)
	}
}
