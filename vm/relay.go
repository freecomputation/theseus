//go:build relay

package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"os"
	"runtime"
	"time"

	ccm "github.com/freecomputation/theseus-ccm"
	link "github.com/freecomputation/theseus-csm/integration"
	"github.com/freecomputation/theseus/internal/wire"
)

func init() { autonomous = relay }

// GRUB sees just two raw sectors. The guest checks every byte before work.
func selector(owner string, g int, head string, receipt [32]byte) []byte {
	text := fmt.Sprintf("# GRUB Environment Block\nowner=%s\ngeneration=%d\nhead=%s\nreceipt=%x\n", owner, g, head, receipt)
	return append([]byte(text), bytes.Repeat([]byte("#"), 1024-len(text))...)
}

func readAt(f *os.File, off int64, n int) ([]byte, error) {
	b := make([]byte, n)
	_, err := f.ReadAt(b, off)
	return b, err
}

func persist(f *os.File, off int64, b []byte) error {
	if _, err := f.WriteAt(b, off); err != nil {
		return err
	}
	if err := f.Sync(); err != nil {
		return err
	}
	got, err := readAt(f, off, len(b))
	if err != nil {
		return err
	}
	if !bytes.Equal(got, b) {
		return bad
	}
	return nil
}

// Reconstruct the tip from all records. A partial write or stale selector
// stops the experiment instead of authorizing an earlier generation.
func current(f *os.File, program ccm.Program) (int, string, []byte, error) {
	env, err := readAt(f, 512, 1024)
	if err != nil {
		return 0, "", nil, err
	}
	var prev, receipt [32]byte
	var saved []byte
	for g := 0; g < 6; g++ {
		raw, err := readAt(f, int64(g+1)<<20, 3*page)
		if err != nil {
			return 0, "", nil, err
		}
		p := link.Page(raw[:page])
		if p.Generation() != uint64(g) || p.Epoch() != uint64(g) || !bytes.Equal(prev[:], p[24:56]) || p[224] > 1 {
			return 0, "", nil, bad
		}
		if _, err = p.Restore(program, raw[page:2*page], raw[2*page:], p.Digest()); err != nil {
			return 0, "", nil, err
		}
		if g > 0 {
			r, err := readAt(f, int64(g)*page, page)
			if err != nil {
				return 0, "", nil, err
			}
			if !bytes.Equal(r[:32], receipt[:]) || !matches(p[:], r[32:64]) || r[64+18] != byte(g) {
				return 0, "", nil, bad
			}
			receipt = sha256.Sum256(r)
			saved = r[64:119]
		}
		if bytes.Equal(env, selector(runtime.GOOS, g, p.Digest(), receipt)) {
			// No later pages may exist, even after a strong rollback of the selector.
			for j := g + 1; j <= 6; j++ {
				slot, err := readAt(f, int64(j+1)<<20, 3*page)
				if err != nil {
					return 0, "", nil, err
				}
				if !bytes.Equal(slot, make([]byte, len(slot))) {
					return 0, "", nil, link.ErrStale
				}
			}
			if (int(p[224])+g)%2 != role-1 {
				return 0, "", nil, bad
			}
			return g, p.Digest(), saved, nil
		}
		prev = sha256.Sum256(p[:])
	}
	return 0, "", nil, bad
}

func relay(program ccm.Program) error {
	if _, err := os.Stat("/theseus-disposable"); err != nil {
		return err
	}
	_, err := os.Stat("/theseus-standby")
	warm := err == nil
	if warm {
		fmt.Println("csm-standby", runtime.GOOS)
		var cmd string
		if _, err = fmt.Scanln(&cmd); err != nil || cmd != "activate" {
			return bad
		}
	} else if !os.IsNotExist(err) {
		return err
	}
	f, err := os.OpenFile(disk, os.O_RDWR, 0)
	if err != nil {
		return err
	}
	defer f.Close()
	if err = refresh(f); err != nil {
		return err
	}
	g, head, saved, err := current(f, program)
	if err != nil {
		return fmt.Errorf("journal: %w", err)
	}
	version, err := release()
	if err != nil {
		return err
	}
	fmt.Println("relay-ready", g, runtime.GOOS, version, head)
	c, err := wire.Open(saved)
	if err != nil {
		return fmt.Errorf("open: %w", err)
	}
	defer c.Close()
	challenge, err := hex.DecodeString(c.Challenge())
	if err != nil || len(challenge) != 16 {
		return bad
	}
	if err = run(program, g, head, challenge); err != nil {
		return fmt.Errorf("execute: %w", err)
	}
	if err = refresh(f); err != nil {
		return err
	}
	p, err := readAt(f, int64(g+2)<<20, page)
	if err != nil {
		return err
	}
	digest := sha256.Sum256(p)
	fmt.Printf("relay-commit %d %s %x\n", g+1, runtime.GOOS, digest)
	state, err := c.Report(g+1, runtime.GOOS, hex.EncodeToString(digest[:]))
	if err != nil {
		return fmt.Errorf("report: %w", err)
	}
	if len(state) != 55 {
		return bad
	}
	r := make([]byte, page)
	if g > 0 {
		last, err := readAt(f, int64(g)*page, page)
		if err != nil {
			return err
		}
		h := sha256.Sum256(last)
		copy(r, h[:])
	}
	copy(r[32:], digest[:])
	copy(r[64:], state)
	if err = persist(f, int64(g+1)*page, r); err != nil {
		return err
	}
	next := "linux"
	if runtime.GOOS == "linux" {
		next = "netbsd"
	}
	if g == 5 {
		next = "done"
	}
	if err = persist(f, 512, selector(next, g+1, hex.EncodeToString(digest[:]), sha256.Sum256(r))); err != nil {
		return err
	}
	// Give the second UART time to drain the ACK before reset.
	time.Sleep(400 * time.Millisecond)
	fmt.Println("relay-next", g+1, next)
	if next == "done" || warm {
		return nil
	}
	return reboot()
}
