//go:build linux && amd64 && flightpeer

// Peer for a two-deep TCP pipeline. Stdlib Linux TCP owns the single
// socket. The link observer independently checks the reconstructed bytes.
package main

import (
	"bufio"
	"crypto/rand"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"strings"
	"time"
)

const rounds = 101

func run() error {
	var wire traffic
	if err := link(&wire); err != nil {
		return err
	}
	fmt.Println("witness-ready")
	line, err := bufio.NewReader(os.Stdin).ReadString('\n')
	if err != nil || strings.TrimSpace(line) != "start flight" {
		return errors.New("expected start flight")
	}
	local := &net.TCPAddr{IP: net.IPv4(192, 0, 2, 2)}
	remote := &net.TCPAddr{IP: net.IPv4(192, 0, 2, 1), Port: 9070}
	c, err := net.DialTCP("tcp4", local, remote)
	if err != nil {
		return err
	}
	fmt.Println("witness-connected", c.LocalAddr(), c.RemoteAddr())
	if err = c.SetDeadline(time.Now().Add(12 * time.Minute)); err != nil {
		return err
	}
	if err = challenge(c, "hello"); err != nil {
		return err
	}
	// Keep the opening challenge distinct so the six-report handshake
	// code can be reused unmodified. There is no drain between reports.
	if err = drained(c); err != nil {
		return err
	}
	if err = next(c, 2); err != nil {
		return err
	}
	start := time.Now()
	in := bufio.NewReaderSize(c, 512)
	for g := 1; g <= rounds; g++ {
		var p [69]byte
		if _, err = io.ReadFull(in, p[:]); err != nil {
			return err
		}
		now := time.Since(start).Microseconds()
		if string(p[:3]) != fmt.Sprintf("%03d", g) || (p[3] != 'a' && p[3] != 'b') || p[68] != '\n' {
			return fmt.Errorf("out of order at %d", g)
		}
		if _, err = hex.DecodeString(string(p[4:68])); err != nil {
			return err
		}
		fmt.Printf("flight-rx %d %s", now, p[:])
		if g+2 <= rounds {
			if err = next(c, g+2); err != nil {
				return err
			}
		}
	}
	if err = drained(c); err != nil {
		return err
	}
	if err = c.SetReadDeadline(time.Now().Add(600 * time.Millisecond)); err != nil {
		return err
	}
	if _, err = in.ReadByte(); !errors.Is(err, os.ErrDeadlineExceeded) {
		return fmt.Errorf("unexpected data or close (%v)", err)
	}
	summary, err := wire.summary()
	fmt.Println(summary)
	if err != nil {
		return err
	}
	fmt.Println("witness-pass", rounds)
	for {
		time.Sleep(time.Minute)
		_ = c.LocalAddr()
	}
}

func next(c *net.TCPConn, n int) error {
	var raw [16]byte
	if _, err := rand.Read(raw[:]); err != nil {
		return err
	}
	request := fmt.Sprintf("%x", raw)
	if _, err := io.WriteString(c, request); err != nil {
		return err
	}
	fmt.Println("flight-tx", n, request)
	return nil
}
func main() {
	if os.Getpid() != 1 || os.Getenv("THESEUS_WITNESS") != "isolated" {
		panic("isolated guest init only")
	}
	fatal(run())
}
