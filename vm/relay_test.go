//go:build relay

package main

import (
	"crypto/sha256"
	"os"
	"runtime"
	"testing"

	ccm "github.com/freecomputation/theseus-ccm"
	link "github.com/freecomputation/theseus-csm/integration"
)

func TestBootSelector(t *testing.T) {
	p, err := ccm.Decode([]byte{1, 0, 0, 1, 7, 0, 0, 0})
	if err != nil {
		t.Fatal(err)
	}
	f, err := os.CreateTemp(t.TempDir(), "disk")
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	if err = f.Truncate(8 << 20); err != nil {
		t.Fatal(err)
	}
	var root link.Page
	copy(root[:], "TCSM0001")
	root[224] = role - 1
	h := sha256.Sum256(make([]byte, page))
	copy(root[56:], h[:])
	state := p.Start([16]byte{}).Snapshot()
	copy(root[88:], state[:])
	env := selector(runtime.GOOS, 0, root.Digest(), [32]byte{})
	for off, b := range map[int64][]byte{512: env, 1 << 20: root[:], (1 << 20) + page: root[:]} {
		if err = persist(f, off, b); err != nil {
			t.Fatal(err)
		}
	}
	if g, head, saved, err := current(f, p); err != nil || g != 0 || head != root.Digest() || saved != nil {
		t.Fatalf("valid seed rejected %d %s %v", g, head, err)
	}
	for _, off := range []int64{512, 513, 1535, 1 << 20, (1 << 20) + page + 224, (1 << 20) + 2*page, 2 << 20, (7 << 20) + 3*page - 1} {
		b, err := readAt(f, off, 1)
		if err != nil {
			t.Fatal(err)
		}
		if err = persist(f, off, []byte{b[0] ^ 1}); err != nil {
			t.Fatal(err)
		}
		if _, _, _, err = current(f, p); err == nil {
			t.Fatal("accepted changed selector, record or stale tip", off)
		}
		if err = persist(f, off, b); err != nil {
			t.Fatal(err)
		}
	}
}
