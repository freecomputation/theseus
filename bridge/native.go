//go:build (linux || netbsd) && amd64

package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/binary"
	"errors"
	"fmt"
	"os"
	"os/exec"
)

const fixture = "0fb0aac2abeff0d01dfc65dc632ed2b17525c817e540b012b9d304502a5ed063"
const frameSize = 512 << 10

// The two operating systems receive disjoint 32 KiB chunks. Frame
// restoration is permitted only for this local, pinned amd64 runtime.
func native(frame []byte) []byte {
	check(fmt.Sprintf("%x", sha256.Sum256(read("/cksum"))) == fixture)
	before, e := os.CreateTemp("/tmp", "in")
	must(e)
	defer before.Close()
	after, e := os.CreateTemp("/tmp", "out")
	must(e)
	defer after.Close()
	app, e := os.Open("/cksum")
	must(e)
	defer app.Close()
	flags := 0
	if frame != nil {
		check(len(frame) == frameSize && binary.LittleEndian.Uint64(frame[104:]) == 0x602a9f)
		_, e = before.WriteAt(frame, 0)
		must(e)
		flags = 3 // resume, final
	}
	cmd := exec.Command("/runtime", make([]string, flags)...)
	cmd.ExtraFiles = []*os.File{before, after, app}
	cmd.Stdin = bytes.NewReader(read("/chunk"))
	out, e := cmd.Output()
	if frame != nil {
		must(e)
		check(len(out) > 0 && len(out) < 80)
		fmt.Printf("bridge-cksum netbsd %s", out)
		return nil
	}
	var exit *exec.ExitError
	check(errors.As(e, &exit) && exit.ExitCode() == 75 && len(out) == 0)
	result := read(after.Name())
	check(len(result) == frameSize && binary.LittleEndian.Uint64(result[104:]) == 0x602a9f)
	fmt.Printf("bridge-cksum linux pc=602a9f sha256=%x\n", sha256.Sum256(result))
	return result
}
