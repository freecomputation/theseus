package main

import (
	"crypto/sha256"
	"testing"
)

func TestFrame(t *testing.T) {
	meta := make([]byte, page)
	image := make([]byte, stateSize)
	bind := func() { h := sha256.Sum256(image); copy(meta[8:], h[:]) }
	bind()
	if checkFrame(image, meta, 0) != nil {
		t.Fatal("empty seed")
	}
	copy(image, "THESEUS1")
	le.PutUint64(image[72:], 32771)
	le.PutUint64(image[80:], 2)
	le.PutUint64(image[88:], 1)
	be.PutUint64(meta[80:], 32771)
	be.PutUint64(meta[88:], 2)
	bind()
	if checkFrame(image, meta, 1) != nil {
		t.Fatal("valid frame")
	}
	for _, pos := range []int{0, 8, 40, 4096, stateSize - 1} {
		image[pos] ^= 1
		if checkFrame(image, meta, 1) == nil {
			t.Fatal("image modification", pos)
		}
		image[pos] ^= 1
	}
	for _, pos := range []int{0, 72, 80, 88} {
		image[pos] ^= 1
		bind()
		if checkFrame(image, meta, 1) == nil {
			t.Fatal("rebound inconsistent frame", pos)
		}
		image[pos] ^= 1
	}
	bind()
	if checkFrame(image, meta, 0) == nil || checkFrame(image, meta, 2) == nil ||
		checkFrame(image[1:], meta, 1) == nil || checkFrame(image, meta[:128], 1) == nil {
		t.Fatal("bad length or generation")
	}
}
