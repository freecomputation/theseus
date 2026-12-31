//go:build linux && amd64

// Peer for the theseus trial. Linux owns all TCP state. The serial adapter
// only moves IP packets and knows nothing about the application protocol.
package main

import (
	"bufio"
	"encoding/hex"
	"errors"
	"fmt"
	"net"
	"os"
	"strings"
	"time"
)

func check(line string, gen int, osName string) error {
	prefix := fmt.Sprintf("%d %s ", gen, osName)
	if !strings.HasPrefix(line, prefix) || len(line) != len(prefix)+65 || !strings.HasSuffix(line, "\n") {
		return fmt.Errorf("expected generation %d on %s, got %q", gen, osName, line)
	}
	digest := line[len(prefix) : len(line)-1]
	_, err := hex.DecodeString(digest)
	if err != nil || strings.ToLower(digest) != digest {
		return errors.New("bad report digest")
	}
	return nil
}

func sequence(cmd string) ([]string, error) {
	a, b := "linux", "netbsd"
	switch strings.TrimSpace(cmd) {
	case "start", "start linux":
	case "start netbsd":
		a, b = b, a
	case "start host":
		a, b = "alpha", "beta"
	case "start bridge":
		return []string{"linux", "theseus", "netbsd"}, nil
	case "start retirecpu":
		return []string{"linux", "theseus"}, nil
	default:
		return nil, errors.New("expected start")
	}
	return []string{a, b, a, b, a, b}, nil
}

func run() error {
	var wire traffic
	if err := link(&wire); err != nil {
		return err
	}
	fmt.Println("witness-ready")
	cmd, err := bufio.NewReader(os.Stdin).ReadString('\n')
	if err != nil {
		return err
	}
	order, err := sequence(cmd)
	if err != nil {
		return err
	}
	local := &net.TCPAddr{IP: net.IPv4(192, 0, 2, 2)}
	remote := &net.TCPAddr{IP: net.IPv4(192, 0, 2, 1), Port: 9070}
	c, err := net.DialTCP("tcp4", local, remote)
	if err != nil {
		return err
	}
	fmt.Println("witness-connected", c.LocalAddr(), c.RemoteAddr())
	if err = challenge(c, "hello"); err != nil {
		return err
	}
	in := bufio.NewReaderSize(c, 256)
	for index, name := range order {
		gen := index + 1
		if err = c.SetDeadline(time.Now().Add(5 * time.Minute)); err != nil {
			return err
		}
		line, err := in.ReadSlice('\n')
		if err != nil {
			return err
		}
		if err = check(string(line), gen, name); err != nil {
			return err
		}
		fmt.Print("witness-rx ", string(line))
		if err = challenge(c, fmt.Sprintf("ack %d", gen)); err != nil {
			return err
		}
	}
	if err = drained(c); err != nil {
		return err
	}
	if err = c.SetReadDeadline(time.Now().Add(400 * time.Millisecond)); err != nil {
		return err
	}
	if _, err = in.ReadByte(); !errors.Is(err, os.ErrDeadlineExceeded) {
		return fmt.Errorf("unexpected data or close after last report (%v)", err)
	}
	line, err := wire.summary()
	fmt.Println(line)
	if err != nil {
		return err
	}
	fmt.Println("witness-pass", len(order))
	// Keep the connection open for the host to inspect the final reports.
	for {
		time.Sleep(time.Minute)
		_ = c.LocalAddr()
	}
}

func main() {
	if os.Getenv("THESEUS_WITNESS") != "isolated" || os.Getpid() != 1 {
		panic("isolated guest init only")
	}
	fatal(run())
}
