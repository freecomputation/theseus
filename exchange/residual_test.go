package main

import (
	"bytes"
	"os"
	"testing"
)

// Export the original peer's writes in command order, including wraparound.
func TestResidual(t *testing.T) {
	var s state
	var cursor uint32
	var out bytes.Buffer
	disk := make([]byte, 16*512)
	rnd, plan := uint32(0x9a3145b7), uint32(0x73afc518)
	for g := 0; g < 100; g++ {
		rnd ^= rnd << 13
		rnd ^= rnd >> 17
		rnd ^= rnd << 5
		plan = 1664525*plan + 1013904223
		cmd := plan >> 31
		s.advance(rnd)
		for j := uint32(0); j <= cmd; j++ {
			pos := (cursor + j) % 8
			s.write(disk, rnd, pos)
			out.Write(disk[(8+pos)*512 : (9+pos)*512])
		}
		cursor = (cursor + 1 + cmd) % 8
	}
	if path := os.Getenv("SECTOR_TRACE"); path != "" {
		if err := os.WriteFile(path, out.Bytes(), 0600); err != nil {
			t.Fatal(err)
		}
	}
}
