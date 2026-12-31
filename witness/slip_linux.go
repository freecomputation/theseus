//go:build linux && amd64

package main

import (
	"bufio"
	"io"
)

const (
	mtu    = 576
	end    = 0xc0
	esc    = 0xdb
	escEnd = 0xdc
	escEsc = 0xdd
)

// SLIP carries one IPv4 packet per frame. Leading END flushes a partial
// frame left by a prior guest on the other end of the serial link.
func transmit(tun io.Reader, serial io.Writer) error {
	packet := make([]byte, mtu)
	frame := make([]byte, 0, 2*mtu+2)
	for {
		n, err := tun.Read(packet)
		if err != nil {
			return err
		}
		if n == 0 || packet[0]>>4 != 4 {
			continue
		}
		frame = append(frame[:0], end)
		for _, b := range packet[:n] {
			switch b {
			case end:
				frame = append(frame, esc, escEnd)
			case esc:
				frame = append(frame, esc, escEsc)
			default:
				frame = append(frame, b)
			}
		}
		frame = append(frame, end)
		if _, err = serial.Write(frame); err != nil {
			return err
		}
	}
}

func receive(serial io.Reader, tun io.Writer) error {
	in := bufio.NewReader(serial)
	packet := make([]byte, 0, mtu)
	escaped, bad := false, false
	for {
		b, err := in.ReadByte()
		if err != nil {
			return err
		}
		if b == end {
			if !bad && !escaped && len(packet) >= 20 && packet[0]>>4 == 4 {
				if _, err = tun.Write(packet); err != nil {
					return err
				}
			}
			packet = packet[:0]
			escaped, bad = false, false
			continue
		}
		if bad || len(packet) == mtu {
			bad = true
			continue
		}
		if escaped {
			escaped = false
			switch b {
			case escEnd:
				b = end
			case escEsc:
				b = esc
			default:
				bad = true
				continue
			}
		} else if b == esc {
			escaped = true
			continue
		}
		packet = append(packet, b)
	}
}
