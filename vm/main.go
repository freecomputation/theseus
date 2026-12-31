package main

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	"encoding/binary"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"runtime"
	"strconv"
	"strings"
	"time"

	ccm "github.com/freecomputation/theseus-ccm"
	"github.com/freecomputation/theseus-csm/block"
	link "github.com/freecomputation/theseus-csm/integration"
)

const (
	page         = link.PageSize
	stateSize    = 512 << 10
	stateOffset  = 16 << 10
	outputOffset = 600 << 10
	inputOffset  = 800 << 10
)

var bad = errors.New("invalid checkpoint")
var be = binary.BigEndian
var le = binary.LittleEndian

func matches(buf, hash []byte) bool {
	h := sha256.Sum256(buf)
	return bytes.Equal(h[:], hash)
}

func checkFrame(image, meta []byte, g int) error {
	if len(meta) != page || len(image) != stateSize || !matches(image, meta[8:40]) {
		return bad
	}
	if g == 0 {
		if !bytes.Equal(image, make([]byte, stateSize)) {
			return bad
		}
		return nil
	}
	if string(image[:8]) != "THESEUS1" || le.Uint64(image[88:]) != uint64(g) ||
		le.Uint64(image[72:]) != be.Uint64(meta[80:]) || le.Uint64(image[80:]) != be.Uint64(meta[88:]) {
		return bad
	}
	return nil
}

func execute(app fixture, g int, image, input []byte) ([]byte, []byte, error) {
	src, e := os.CreateTemp("/tmp", "in")
	if e != nil {
		return nil, nil, e
	}
	defer os.Remove(src.Name())
	defer src.Close()
	dst, e := os.CreateTemp("/tmp", "out")
	if e != nil {
		return nil, nil, e
	}
	defer os.Remove(dst.Name())
	defer dst.Close()
	flags := 0
	if g > 0 {
		if _, e = src.WriteAt(image, 0); e != nil {
			return nil, nil, e
		}
		flags = 1
	}
	if g == 5 {
		flags += 2
	}
	path := "/app"
	files := []*os.File{src, dst}
	if app.name != "" {
		executable, e := os.Open(app.path())
		if e != nil {
			return nil, nil, e
		}
		defer executable.Close()
		files = append(files, executable)
		path = "/runtime-" + app.name
	}
	cmd := exec.Command(path, make([]string, flags)...)
	cmd.Stdin = bytes.NewReader(input)
	cmd.ExtraFiles = files
	cmd.WaitDelay = 5 * time.Second
	output, e := cmd.Output()
	if g < 5 {
		var ex *exec.ExitError
		if !errors.As(e, &ex) || ex.ExitCode() != 75 {
			return nil, nil, fmt.Errorf("suspension failed %v", e)
		}
	} else if e != nil {
		return nil, nil, e
	}
	next, e := os.ReadFile(dst.Name())
	if e != nil {
		return nil, nil, e
	}
	if len(output) > 128<<10 || (g == 5 && len(next) != 0) || (g < 5 && len(next) != stateSize) {
		return nil, nil, bad
	}
	return next, output, nil
}

func run(program ccm.Program, g int, digest string, challenge []byte) error {
	if g < 0 || g >= 6 {
		return link.ErrStale
	}
	f, e := os.OpenFile(disk, os.O_RDWR, 0)
	if e != nil {
		return e
	}
	defer f.Close()
	if e = refresh(f); e != nil {
		return e
	}
	base := int64(g+1) << 20
	successor := base + (1 << 20)
	raw := make([]byte, 3*page)
	if _, e = f.ReadAt(raw, successor); e != nil {
		return e
	}
	if !bytes.Equal(raw, make([]byte, len(raw))) {
		return link.ErrStale
	}
	if _, e = f.ReadAt(raw, base); e != nil {
		return e
	}
	var p link.Page
	copy(p[:], raw[:page])
	meta := raw[2*page:]
	if p.Generation() != uint64(g) || p.Epoch() != uint64(g) || p.Digest() != digest {
		return link.ErrStale
	}
	if _, e = p.Restore(program, raw[page:2*page], meta, digest); e != nil {
		return e
	}
	if (int(p[224])+g)%2 != role-1 {
		return errors.New("wrong owner")
	}
	app, e := checkApp(meta)
	if e != nil {
		return e
	}
	n := be.Uint32(meta[128+4*g:])
	if n > 65536 {
		return bad
	}
	image := make([]byte, stateSize)
	if _, e = f.ReadAt(image, base+stateOffset); e != nil {
		return e
	}
	if e = checkFrame(image, meta, g); e != nil {
		return e
	}
	input := make([]byte, 65536)
	if _, e = f.ReadAt(input, base+inputOffset); e != nil {
		return e
	}
	input = input[:n]
	if !matches(input, meta[160+32*g:192+32*g]) {
		return errors.New("wrong input")
	}
	budget := uint64(777)
	if g == 5 {
		budget = 10000
	}
	q, e := p.Next(program, raw[page:2*page], meta, digest, uint64(g+1), budget)
	if e != nil {
		return e
	}
	// The independent client supplies fresh data after each commit.
	// Bind it into the successor and make the actual native result depend on it.
	if challenge != nil {
		if len(challenge) != 16 || len(input) < 16 {
			return bad
		}
		copy(input, challenge)
		copy(meta[384+16*g:], challenge)
	}
	next, output, e := execute(app, g, image, input)
	if e != nil {
		return e
	}
	h := sha256.Sum256(next)
	copy(meta[8:40], h[:])
	h = sha256.Sum256(output)
	copy(meta[40:72], h[:])
	be.PutUint64(meta[72:], uint64(len(output)))
	be.PutUint64(meta[80:], be.Uint64(meta[80:])+uint64(n))
	be.PutUint64(meta[88:], be.Uint64(meta[88:])+uint64(len(output)))
	if g < 5 {
		if e = checkFrame(next, meta, g+1); e != nil {
			return e
		}
		if _, e = f.WriteAt(next, successor+stateOffset); e != nil {
			return e
		}
	}
	if len(output) > 0 {
		padded := make([]byte, (len(output)+511)&^511)
		copy(padded, output)
		if _, e = f.WriteAt(padded, successor+outputOffset); e != nil {
			return e
		}
	}
	if e = f.Sync(); e != nil {
		return e
	}
	h = sha256.Sum256(meta)
	copy(q[56:88], h[:])
	copy(raw, q[:])
	copy(raw[page:], q[:])
	d, e := block.Open(f, 8<<20, "/bin/driver-v1")
	if e != nil {
		return e
	}
	defer d.Close()
	var swap error
	swapped := false
	_, e = d.Do(block.Request{Op: block.Write, Offset: uint64(successor), Length: 3 * page, Data: raw}, func() {
		if !swapped {
			swapped = true
			swap = d.Swap("/bin/driver-v2", "v2")
		}
	})
	if e != nil {
		return e
	}
	if swap != nil {
		return swap
	}
	if !swapped {
		return errors.New("missed driver swap")
	}
	_, e = d.Do(block.Request{Op: block.Flush}, nil)
	return e
}

var autonomous func(ccm.Program) error

func main() {
	if os.Getenv("CSM_BRIDGE") != "isolated" {
		panic("guest only")
	}
	code, e := os.ReadFile("/program")
	if e != nil {
		panic(e)
	}
	program, e := ccm.Decode(code)
	if e != nil {
		panic(e)
	}
	if autonomous != nil {
		if e := autonomous(program); e != nil {
			fmt.Println("relay-error", e)
		}
		// Stay in the disposable guest until the observer collects the log.
		for {
			time.Sleep(time.Hour)
		}
	}
	fmt.Println("csm-ready", runtime.GOOS)
	s := bufio.NewScanner(os.Stdin)
	for s.Scan() {
		fields := strings.Fields(s.Text())
		if len(fields) != 2 {
			fmt.Println("csm-error syntax")
			continue
		}
		if fields[0] == "probe" {
			path := "/bin/sh"
			if runtime.GOOS == "linux" {
				path = "/bin/busybox"
			}
			b, err := os.ReadFile(path)
			if err != nil {
				panic(err)
			}
			version, err := release()
			if err != nil {
				panic(err)
			}
			fmt.Printf("csm-proof %s %s %x\n", runtime.GOOS, version, sha256.Sum256(append([]byte(fields[1]), b...)))
			continue
		}
		if _, ok := fixtures[fields[0]]; ok {
			if e := reference(fields[0], fields[1]); e != nil {
				fmt.Println("csm-error", e)
			} else {
				fmt.Println("csm-reference ok")
			}
			continue
		}
		g, e := strconv.Atoi(fields[0])
		if e == nil {
			e = run(program, g, fields[1], nil)
		}
		if e != nil {
			fmt.Println("csm-error", e)
		} else {
			fmt.Println("csm-done", g+1)
		}
	}
}
