//go:build linux && amd64

package main

import (
	"encoding/binary"
	"errors"
	"fmt"
	"io"
	"sync"
)

// Observe the witness kernel's TUN device in both directions. This is
// independent of the server protocol and the application transcript.
type observed struct {
	io.ReadWriter
	wire *traffic
}

func (t observed) Read(p []byte) (int, error) {
	n, err := t.ReadWriter.Read(p)
	t.wire.record(p[:n], true)
	return n, err
}

func (t observed) Write(p []byte) (int, error) {
	t.wire.record(p, false)
	return t.ReadWriter.Write(p)
}

type traffic struct {
	mu                    sync.Mutex
	syn, synack, rst, fin int
	clientPort            uint16
	clientSeq, serverSeq  uint32
	established, invalid  bool
}

func (w *traffic) record(p []byte, out bool) {
	if len(p) < 20 || p[0]>>4 != 4 || p[9] != 6 {
		return
	}
	w.mu.Lock()
	defer w.mu.Unlock()
	be := binary.BigEndian
	h := int(p[0]&15) * 4
	// This dedicated point-to-point link uses unfragmented IPv4 only.
	if h < 20 || len(p) < h+20 || int(be.Uint16(p[2:])) != len(p) || be.Uint16(p[6:])&0x3fff != 0 {
		w.invalid = true
		return
	}
	tcp := p[h:]
	client, server := be.Uint32(p[12:]), be.Uint32(p[16:])
	local, remote := be.Uint16(tcp), be.Uint16(tcp[2:])
	if !out {
		client, server = server, client
		local, remote = remote, local
	}
	if client != 0xc0000202 || server != 0xc0000201 || remote != 9070 || local == 0 || (w.clientPort != 0 && local != w.clientPort) {
		w.invalid = true
	}
	w.clientPort = local
	seq, ack := be.Uint32(tcp[4:]), be.Uint32(tcp[8:])
	flags := tcp[13]
	if flags&4 != 0 {
		w.rst++
	}
	if flags&1 != 0 {
		w.fin++
	}
	switch flags & 0x12 {
	case 0x02:
		if !out || (w.syn > 0 && seq != w.clientSeq) {
			w.invalid = true
		}
		w.syn++
		w.clientSeq = seq
	case 0x12:
		if out || w.syn == 0 || ack != w.clientSeq+1 || (w.synack > 0 && seq != w.serverSeq) {
			w.invalid = true
		}
		w.synack++
		w.serverSeq = seq
	case 0x10:
		if out && w.synack > 0 && seq == w.clientSeq+1 && ack == w.serverSeq+1 {
			w.established = true
		}
	}
}

func (w *traffic) summary() (string, error) {
	w.mu.Lock()
	defer w.mu.Unlock()
	line := fmt.Sprintf("witness-wire syn=%d synack=%d rst=%d fin=%d", w.syn, w.synack, w.rst, w.fin)
	if !w.established || w.invalid || w.rst != 0 || w.fin != 0 {
		return line, errors.New("expected one intact TCP connection")
	}
	return line, nil
}
