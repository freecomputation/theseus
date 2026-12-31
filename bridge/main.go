//go:build (linux || netbsd) && amd64

// Guest-side executable. Only runs in a disposable theseus test machine.
package main

import (
	"fmt"
	ccm "github.com/freecomputation/theseus-ccm"
	"os"
	"runtime"
)

func must(err error) {
	if err != nil {
		panic(err)
	}
}
func check(ok bool) {
	if !ok {
		panic("bridge invariant")
	}
}
func read(path string) []byte { b, e := os.ReadFile(path); must(e); return b }
func main() {
	check(os.Getenv("THESEUS_BRIDGE") == "disposable")
	b := read("/program")
	p, e := ccm.Decode(b)
	must(e)
	check(len(b) == 28)
	fmt.Printf("bridge-release %s %s\n", runtime.GOOS, release())
	run(p, b)
	panic("unexpected return")
}
