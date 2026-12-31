package wire

import (
	"bytes"
	"errors"
	"fmt"
	"io"
	"strings"
	"testing"
)

const testPort = 41999

// Reverse the endpoint tuple, preserving both one's complement checksums.
func incoming(s segment) []byte {
	p := s.packet()
	be.PutUint32(p[12:], client)
	be.PutUint32(p[16:], server)
	be.PutUint16(p[20:], s.port)
	be.PutUint16(p[22:], service)
	return p
}

func TestPacket(t *testing.T) {
	want := segment{testPort, 123, 456, psh | ack, []byte{end, esc, 5}}
	p := incoming(want)
	s, ok := parse(p)
	if !ok || s.seq != want.seq || s.ack != want.ack || s.flags != want.flags ||
		!bytes.Equal(s.data, want.data) || s.port != testPort {
		t.Fatal("could not decode odd-length client segment")
	}
	for i := range p {
		p[i] ^= 1
		if _, ok := parse(p); ok {
			t.Fatalf("accepted corruption at %d", i)
		}
		p[i] ^= 1
		if _, ok := parse(p[:i]); ok {
			t.Fatalf("accepted truncation at %d", i)
		}
	}
	if _, ok := parse(want.packet()); ok {
		t.Fatal("accepted own packet")
	}
}

func TestSLIP(t *testing.T) {
	var d decoder
	for _, raw := range [][]byte{
		{end, 1, esc, end},
		{end, esc, 0, 2, end},
		frame(bytes.Repeat([]byte{esc}, mtu+1)),
	} {
		for _, b := range raw {
			if d.feed(b) != nil {
				t.Fatal("bad SLIP frame survived")
			}
		}
	}
	data := bytes.Repeat([]byte{esc, end}, mtu/2)
	var p []byte
	for _, b := range frame(data) {
		p = d.feed(b)
	}
	if !bytes.Equal(p, data) {
		t.Fatal("lost valid frame after bad ones")
	}
}

func TestCheckpoint(t *testing.T) {
	c := Conn{port: testPort, snd: 55, rcv: 77, completed: 1, challenge: strings.Repeat("a1", 16)}
	data := c.save()
	var next Conn
	if len(data) != 55 || next.restore(data) != nil || !bytes.Equal(data, next.save()) {
		t.Fatal("round trip failed")
	}
	for i := range data {
		data[i] ^= 1
		if next.restore(data) == nil {
			t.Fatalf("accepted corruption at %d", i)
		}
		data[i] ^= 1
		if next.restore(data[:i]) == nil {
			t.Fatalf("accepted truncation at %d", i)
		}
	}
	if _, err := next.Report(1, "linux", strings.Repeat("b", 64)); err == nil {
		t.Fatal("replay")
	}
}

// Script an isolated peer that answers the SYN-ACK and splits each
// subsequent reply across segments, duplicating the first fragment.
type peer struct {
	bytes.Buffer
	handshakes, reports, acks int
	next                      uint32
}

func (*peer) Close() error { return nil }

func (p *peer) queue(s segment) {
	p.Buffer.Write(frame(incoming(s)))
}

func (p *peer) Write(data []byte) (int, error) {
	var d decoder
	var raw []byte
	for _, b := range data {
		raw = d.feed(b)
	}
	if len(raw) < 40 || checksum(raw[:20], 0) != 0 || tcpSum(raw[20:]) != 0 {
		return 0, errors.New("invalid server packet")
	}
	seq := be.Uint32(raw[24:])
	reply := segment{port: testPort, seq: be.Uint32(raw[28:]), flags: ack}
	switch raw[33] {
	case syn | ack:
		p.handshakes++
		p.next = seq + 1
		reply.ack = p.next
		p.queue(reply)
		reply.data = []byte("hello " + strings.Repeat("0", 32) + "\n")
		p.queue(reply)
	case psh | ack:
		p.reports++
		if seq != p.next {
			return 0, errors.New("unexpected server sequence")
		}
		p.next += uint32(len(raw) - 40)
		reply.ack = p.next
		line := fmt.Sprintf("ack %d %032x\n", p.reports, p.reports)
		reply.data = []byte(line[:11])
		p.queue(reply)
		p.queue(reply)
		reply.seq += 11
		reply.data = []byte(line[11:])
		p.queue(reply)
	case ack:
		p.acks++
	default:
		return 0, errors.New("invalid flags")
	}
	return len(data), nil
}

func TestContinue(t *testing.T) {
	p := new(peer)
	// The first challenge crosses the 32-bit sequence boundary.
	p.queue(segment{port: testPort, seq: 0xfffffff1, flags: syn})
	c := Conn{link: p}
	if err := c.accept(); err != nil {
		t.Fatal(err)
	}
	if c.rcv != 25 || c.Challenge() != strings.Repeat("0", 32) {
		t.Fatal("bad initial state")
	}
	for g := 1; g <= 6; g++ {
		osName := []string{"netbsd", "linux"}[g%2]
		data, err := c.Report(g, osName, strings.Repeat("0", 64))
		if err != nil {
			t.Fatal(err)
		}
		c = Conn{link: p}
		if err = c.restore(data); err != nil {
			t.Fatal(err)
		}
		if c.Challenge() != fmt.Sprintf("%032x", g) || c.rcv != 25+39*uint32(g) {
			t.Fatal("wrong state")
		}
	}
	if p.handshakes != 1 || p.acks != 19 || p.reports != 6 || p.Len() != 0 {
		t.Fatal("unexpected packet counts")
	}
}

func TestRejectedReplies(t *testing.T) {
	for _, s := range []segment{
		{port: testPort, flags: syn},
		{port: testPort, flags: rst},
		{port: testPort, flags: fin},
		{port: testPort, flags: ack, ack: 73, data: []byte("ack 2 " + strings.Repeat("a", 32) + "\n")},
		{port: testPort, flags: ack, ack: 73, data: []byte("ack 1 " + strings.Repeat("0", 32) + "\n")},
	} {
		p := new(peer)
		p.queue(s)
		c := Conn{link: p, port: testPort, challenge: strings.Repeat("0", 32)}
		if _, err := c.Report(1, "linux", strings.Repeat("a", 64)); err == nil || err == io.EOF || c.completed != 0 {
			t.Fatalf("expected rejection, got %v", err)
		}
	}
}
