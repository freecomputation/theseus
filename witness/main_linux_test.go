//go:build linux && amd64

package main

import (
	"bytes"
	"io"
	"strings"
	"testing"
)

func TestSlip(t *testing.T) {
	data := bytes.Repeat([]byte{end, esc}, mtu/2)
	data[0] = 0x45
	var frame, packets bytes.Buffer
	if err := transmit(bytes.NewReader(data), &frame); err != io.EOF {
		t.Fatal(err)
	}
	b := frame.Bytes()
	if !bytes.HasPrefix(b, []byte{end, 0x45, esc, escEsc, esc, escEnd}) || b[len(b)-1] != end {
		t.Fatal("bad framing")
	}
	// Invalid escape, incomplete escape and oversized packet must be
	// discarded without corrupting the next valid frame.
	var raw bytes.Buffer
	raw.Write(data[:1])
	raw.Write(make([]byte, 20))
	raw.Write([]byte{esc, 0, end})
	raw.Write(data[:1])
	raw.Write(make([]byte, 20))
	raw.Write([]byte{esc, end})
	raw.Write(data[:1])
	raw.Write(make([]byte, mtu))
	raw.Write(b)
	if err := receive(&raw, &packets); err != io.EOF {
		t.Fatal(err)
	}
	if !bytes.Equal(packets.Bytes(), data) {
		t.Fatal("SLIP framing lost or added a packet")
	}
}

func TestReports(t *testing.T) {
	digest := strings.Repeat("a1", 32)
	line := "2 netbsd " + digest + "\n"
	if err := check(line, 2, "netbsd"); err != nil {
		t.Fatal(err)
	}
	if err := check(line, 3, "linux"); err == nil {
		t.Fatal("accepted duplicate")
	}
	for _, bad := range []string{
		"1 netbsd " + digest + "\n", "2 linux " + digest + "\n",
		"2 netbsd " + strings.ToUpper(digest) + "\n", "2 netbsd " + digest[1:] + "x\n",
		line[:len(line)-1], line + "\n", "2 netbsd  " + digest + "\n",
	} {
		if check(bad, 2, "netbsd") == nil {
			t.Errorf("accepted %q", bad)
		}
	}
}

func TestSequence(t *testing.T) {
	for cmd, want := range map[string]string{
		"start":           "linux netbsd linux netbsd linux netbsd",
		"start linux":     "linux netbsd linux netbsd linux netbsd",
		"start netbsd":    "netbsd linux netbsd linux netbsd linux",
		"start host":      "alpha beta alpha beta alpha beta",
		"start bridge":    "linux theseus netbsd",
		"start retirecpu": "linux theseus",
	} {
		got, err := sequence(cmd + "\n")
		if err != nil || strings.Join(got, " ") != want {
			t.Fatalf("%q: got %v (%v)", cmd, got, err)
		}
	}
	if _, err := sequence("start unknown"); err == nil {
		t.Fatal("unknown mode accepted")
	}
	digest := strings.Repeat("a0", 32)
	if err := check("2 theseus "+digest+"\n", 2, "theseus"); err != nil {
		t.Fatal(err)
	}
	if err := check("2 netbsd "+digest+"\n", 2, "theseus"); err == nil {
		t.Fatal("wrong owner accepted")
	}
}
