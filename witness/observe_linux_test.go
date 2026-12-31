//go:build linux && amd64

package main

import (
	"bytes"
	"encoding/binary"
	"testing"
)

// Synthetic IPv4 headers for the passive counter, never sent to the kernel.
func fixture(out bool, flags byte, seq, ack uint32) []byte {
	const local = 0xc0000202
	const remote = 0xc0000201
	p := make([]byte, 40)
	p[0], p[9], p[32], p[33] = 0x45, 6, 0x50, flags
	be := binary.BigEndian
	be.PutUint16(p[2:], 40)
	src, dst := uint32(local), uint32(remote)
	a, b := uint16(60001), uint16(9070)
	if !out {
		src, dst = dst, src
		a, b = b, a
	}
	be.PutUint32(p[12:], src)
	be.PutUint32(p[16:], dst)
	be.PutUint16(p[20:], a)
	be.PutUint16(p[22:], b)
	be.PutUint32(p[24:], seq)
	be.PutUint32(p[28:], ack)
	return p
}

func TestObservation(t *testing.T) {
	var w traffic
	var buf bytes.Buffer
	dev := observed{&buf, &w}
	next := func(packet []byte) {
		buf.Reset()
		buf.Write(packet)
		got := make([]byte, len(packet))
		if n, err := dev.Read(got); err != nil || n != len(packet) || !bytes.Equal(packet, got) {
			t.Fatal("reader changed packet")
		}
	}
	// Retransmitted SYNs including wrapping initial sequence numbers.
	for i := 0; i < 2; i++ {
		next(fixture(true, 2, ^uint32(0), 0))
		reply := fixture(false, 18, 7, 0)
		if _, err := dev.Write(reply); err != nil || !bytes.Equal(buf.Bytes(), reply) {
			t.Fatal("writer changed packet")
		}
	}
	if _, e := w.summary(); e == nil {
		t.Fatal("incomplete handshake")
	}
	next(fixture(true, 16, 0, 8))
	if line, e := w.summary(); e != nil || line != "witness-wire syn=2 synack=2 rst=0 fin=0" {
		t.Fatal(line, e)
	}
}

func TestConnectionChange(t *testing.T) {
	for _, tc := range []struct {
		name   string
		out    bool
		packet []byte
	}{
		{"changed SYN", true, fixture(true, 2, 17, 0)},
		{"changed SYN-ACK", false, fixture(false, 18, 12, 11)},
		{"wrong ACK", false, fixture(false, 18, 20, 12)},
		{"inbound reset", false, fixture(false, 4, 21, 11)},
		{"outbound reset", true, fixture(true, 4, 11, 21)},
		{"inbound FIN", false, fixture(false, 17, 21, 11)},
		{"outbound FIN", true, fixture(true, 17, 11, 21)},
		{"swapped direction", false, fixture(true, 2, 10, 0)},
		{"short header", true, fixture(true, 16, 11, 21)[:24]},
		{"changed port", true, fixture(true, 16, 11, 21)},
	} {
		t.Run(tc.name, func(t *testing.T) {
			var w traffic
			w.record(fixture(true, 2, 10, 0), true)
			w.record(fixture(false, 18, 20, 11), false)
			w.record(fixture(true, 16, 11, 21), true)
			if _, e := w.summary(); e != nil {
				t.Fatal(e)
			}
			if tc.name == "changed port" {
				tc.packet[21]++
			}
			w.record(tc.packet, tc.out)
			if _, e := w.summary(); e == nil {
				t.Fatal("accepted broken flow")
			}
		})
	}
}
