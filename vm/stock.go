package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"runtime"
	"time"
)

type fixture struct {
	name, sha string
}

var fixtures = map[string]fixture{
	"STOCKWC1": {"wc", "dc5db107be75013cb01068d59cf6060e1092f71f030915becec3cde5cca56f4a"},
	"STOCKCK1": {"cksum", "0fb0aac2abeff0d01dfc65dc632ed2b17525c817e540b012b9d304502a5ed063"},
}

func (a fixture) path() string { return "/usr/bin/" + a.name }

func (a fixture) verify() error {
	data, e := os.ReadFile(a.path())
	if e != nil {
		return e
	}
	if fmt.Sprintf("%x", sha256.Sum256(data)) != a.sha {
		return errors.New("wrong executable")
	}
	return nil
}

// The normal NetBSD interpreter runs the complete fixture once without
// using the compatibility runtime. No reference bytes enter the journal.
func reference(tag, digest string) error {
	a, ok := fixtures[tag]
	if !ok || runtime.GOOS != "netbsd" {
		return bad
	}
	if e := a.verify(); e != nil {
		return e
	}
	f, e := os.OpenFile(disk, os.O_RDONLY, 0)
	if e != nil {
		return e
	}
	defer f.Close()
	meta := make([]byte, page)
	if _, e = f.ReadAt(meta, (1<<20)+2*page); e != nil {
		return e
	}
	if string(meta[:8]) != tag {
		return bad
	}
	var input bytes.Buffer
	for g := 0; g < 6; g++ {
		n := be.Uint32(meta[128+4*g:])
		if n > 65536 {
			return bad
		}
		chunk := make([]byte, 65536)
		if _, e = f.ReadAt(chunk, (int64(g+1)<<20)+inputOffset); e != nil {
			return e
		}
		if !matches(chunk[:n], meta[160+32*g:192+32*g]) {
			return bad
		}
		input.Write(chunk[:n])
	}
	cmd := exec.Command(a.path())
	cmd.Env = []string{"LC_ALL=C"}
	cmd.Stdin = &input
	cmd.WaitDelay = 5 * time.Second
	output, e := cmd.CombinedOutput()
	if e != nil {
		return fmt.Errorf("reference %v %q", e, output)
	}
	if fmt.Sprintf("%x", sha256.Sum256(output)) != digest {
		return fmt.Errorf("reference mismatch %q", output)
	}
	return nil
}

func checkApp(meta []byte) (fixture, error) {
	if string(meta[:8]) == "ZPIPE001" {
		return fixture{}, nil
	}
	a, ok := fixtures[string(meta[:8])]
	if !ok || hex.EncodeToString(meta[352:384]) != a.sha {
		return fixture{}, bad
	}
	return a, a.verify()
}
