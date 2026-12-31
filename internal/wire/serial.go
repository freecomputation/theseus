package wire

import (
	"os"
	"syscall"
	"unsafe"
)

// This is the isolated guest's second UART, never the console.
type serial struct{ *os.File }

func openPort() (*serial, error) {
	f, err := os.OpenFile(device, os.O_RDWR|syscall.O_NOCTTY, 0)
	if err != nil {
		return nil, err
	}
	t := syscall.Termios{
		Cflag:  syscall.CS8 | syscall.CREAD | syscall.CLOCAL | baudFlags,
		Ispeed: syscall.B115200,
		Ospeed: syscall.B115200,
	}
	// Return every 200 ms even when idle, to service retransmission timers.
	t.Cc[syscall.VMIN], t.Cc[syscall.VTIME] = 0, 2
	_, _, errno := syscall.Syscall(syscall.SYS_IOCTL, f.Fd(), setTermios, uintptr(unsafe.Pointer(&t)))
	if errno != 0 {
		f.Close()
		return nil, errno
	}
	return &serial{f}, nil
}

// Keep a zero-byte timeout distinct from EOF.
func (s *serial) Read(buf []byte) (int, error) {
	for {
		n, err := syscall.Read(int(s.Fd()), buf)
		if err != syscall.EINTR {
			return n, err
		}
	}
}

const (
	end    = 0xc0
	esc    = 0xdb
	escEnd = 0xdc
	escEsc = 0xdd
	mtu    = 576
)

func frame(packet []byte) []byte {
	raw := []byte{end}
	for _, b := range packet {
		switch b {
		case end:
			raw = append(raw, esc, escEnd)
		case esc:
			raw = append(raw, esc, escEsc)
		default:
			raw = append(raw, b)
		}
	}
	return append(raw, end)
}

type decoder struct {
	buf              []byte
	escaped, invalid bool
}

// Discard partial or oversized SLIP frames through the next END.
func (d *decoder) feed(b byte) []byte {
	if b == end {
		p := d.buf
		if d.escaped || d.invalid {
			p = nil
		}
		*d = decoder{}
		return p
	}
	if d.invalid || len(d.buf) >= mtu {
		d.invalid = true
		return nil
	}
	if d.escaped {
		d.escaped = false
		switch b {
		case escEnd:
			b = end
		case escEsc:
			b = esc
		default:
			d.invalid = true
			return nil
		}
	} else if b == esc {
		d.escaped = true
		return nil
	}
	d.buf = append(d.buf, b)
	return nil
}
