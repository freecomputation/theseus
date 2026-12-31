package main

import (
	"encoding/hex"
	"os"
	"strings"
	"testing"
)

func TestStockIdentities(t *testing.T) {
	pins, e := os.ReadFile("../stock/fixtures.sha256")
	if e != nil {
		t.Fatal(e)
	}
	for tag, a := range fixtures {
		if !strings.Contains(string(pins), a.sha+"  "+a.name+"\n") {
			t.Fatal("build and guest pins differ", tag)
		}
		meta := make([]byte, page)
		copy(meta, tag)
		digest, e := hex.DecodeString(a.sha)
		if e != nil || len(digest) != 32 {
			t.Fatal("invalid digest")
		}
		copy(meta[352:], digest)
		for i := 352; i < 384; i++ {
			meta[i] ^= 1
			if _, e := checkApp(meta); e != bad {
				t.Fatal("changed executable binding", i)
			}
			meta[i] ^= 1
		}
		meta[0] ^= 1
		if _, e := checkApp(meta); e != bad {
			t.Fatal("unknown program accepted")
		}
	}
}
