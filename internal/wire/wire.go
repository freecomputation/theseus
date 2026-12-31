// Package wire implements only the server side of the isolated theseus
// serial test. One client, one outstanding line, no routing or socket API.
// Checkpoints are legal only after a peer's complete reply acknowledges
// the previous line. There are no in-flight data bytes to reconstruct.
package wire

import (
	"encoding/hex"
	"errors"
	"fmt"
	"hash/crc32"
	"io"
	"strings"
	"time"
)

const stateSize = 55

type Conn struct {
	link      io.ReadWriteCloser
	port      uint16
	snd, rcv  uint32
	completed int
	challenge string
	slip      decoder
	pending   []byte
}

func (c *Conn) Challenge() string { return c.challenge }

// Close releases the UART only. No FIN is sent at a handoff.
func (c *Conn) Close() error { return c.link.Close() }

func lowerHex(s string, n int) bool {
	if len(s) != n || strings.ToLower(s) != s {
		return false
	}
	_, err := hex.DecodeString(s)
	return err == nil
}

func (c *Conn) save() []byte {
	buf := make([]byte, stateSize)
	copy(buf, "WIRETCP1")
	be.PutUint16(buf[8:], c.port)
	be.PutUint32(buf[10:], c.snd)
	be.PutUint32(buf[14:], c.rcv)
	buf[18] = byte(c.completed)
	copy(buf[19:51], c.challenge)
	be.PutUint32(buf[51:], crc32.ChecksumIEEE(buf[:51]))
	return buf
}

func (c *Conn) restore(buf []byte) error {
	if len(buf) != stateSize || string(buf[:8]) != "WIRETCP1" ||
		be.Uint32(buf[51:]) != crc32.ChecksumIEEE(buf[:51]) || be.Uint16(buf[8:]) == 0 ||
		buf[18] < 1 || buf[18] > 6 || !lowerHex(string(buf[19:51]), 32) {
		return errors.New("invalid wire checkpoint")
	}
	c.port = be.Uint16(buf[8:])
	c.snd = be.Uint32(buf[10:])
	c.rcv = be.Uint32(buf[14:])
	c.completed = int(buf[18])
	c.challenge = string(buf[19:51])
	return nil
}

// Open accepts one Linux client on first boot. Subsequent guests must
// provide a checkpoint and cannot substitute a new handshake.
func Open(saved []byte) (*Conn, error) {
	c := new(Conn)
	if saved != nil {
		if err := c.restore(saved); err != nil {
			return nil, err
		}
	}
	f, err := openPort()
	if err != nil {
		return nil, err
	}
	c.link = f
	if saved == nil {
		if err = c.accept(); err != nil {
			c.Close()
			return nil, err
		}
	}
	return c, nil
}

func (c *Conn) accept() error {
	deadline := time.Now().Add(45 * time.Second)
	for time.Now().Before(deadline) {
		s, ok, err := c.receive()
		if err != nil {
			return err
		}
		if ok && s.flags&(syn|ack|fin|rst) == syn && len(s.data) == 0 {
			c.port = s.port
			c.rcv = s.seq + 1
			c.snd = uint32(time.Now().UnixNano())
			return c.exchange(syn|ack, nil, "hello ")
		}
	}
	return errors.New("wire timeout waiting for syn")
}

func (c *Conn) Report(generation int, osName, digest string) ([]byte, error) {
	if generation != c.completed+1 || generation > 6 || (osName != "linux" && osName != "netbsd") ||
		!lowerHex(digest, 64) {
		return nil, errors.New("invalid wire report")
	}
	report := fmt.Sprintf("%d %s %s\n", generation, osName, digest)
	if err := c.exchange(psh|ack, []byte(report), fmt.Sprintf("ack %d ", generation)); err != nil {
		return nil, err
	}
	c.completed = generation
	return c.save(), nil
}

func (c *Conn) send(s segment) error {
	raw := frame(s.packet())
	n, err := c.link.Write(raw)
	if err == nil && n != len(raw) {
		return io.ErrShortWrite
	}
	return err
}

// At most one blocking UART read per call. The tty timer periodically
// returns zero bytes to let exchange check its deadlines.
func (c *Conn) receive() (segment, bool, error) {
	if len(c.pending) == 0 {
		var buf [256]byte
		n, err := c.link.Read(buf[:])
		if err != nil {
			return segment{}, false, err
		}
		c.pending = buf[:n]
	}
	for len(c.pending) > 0 {
		b := c.pending[0]
		c.pending = c.pending[1:]
		if p := c.slip.feed(b); p != nil {
			if s, ok := parse(p); ok {
				return s, true, nil
			}
		}
	}
	return segment{}, false, nil
}

func (c *Conn) exchange(flags byte, data []byte, prefix string) error {
	out := segment{c.port, c.snd, c.rcv, flags, data}
	c.snd += uint32(len(data))
	if flags&syn != 0 {
		c.snd++
	}
	deadline := time.Now().Add(45 * time.Second)
	var retry time.Time
	var line []byte
	confirmed := false
	for time.Now().Before(deadline) {
		if !confirmed && time.Now().After(retry) {
			if err := c.send(out); err != nil {
				return err
			}
			retry = time.Now().Add(time.Second)
		}
		s, ok, err := c.receive()
		if err != nil {
			return err
		}
		if !ok || s.port != c.port {
			continue
		}
		if s.flags&(rst|fin) != 0 {
			return errors.New("wire client disconnected")
		}
		if s.flags&syn != 0 {
			if flags&syn == 0 || s.seq+1 != c.rcv {
				return errors.New("wire reconnect")
			}
			retry = time.Time{}
			continue
		}
		if s.flags&ack == 0 {
			continue
		}
		if s.ack == c.snd {
			confirmed = true
		}
		if len(s.data) == 0 {
			continue
		}
		// Drop future data. Trim a retransmitted prefix in sequence space,
		// including the case where the 32-bit sequence number wraps.
		skip := c.rcv - s.seq
		if confirmed && s.ack == c.snd && skip < uint32(len(s.data)) {
			line = append(line, s.data[skip:]...)
			c.rcv += uint32(len(s.data)) - skip
		}
		if err := c.send(segment{c.port, c.snd, c.rcv, ack, nil}); err != nil {
			return err
		}
		if len(line) < len(prefix)+33 {
			continue
		}
		reply := string(line[len(prefix) : len(line)-1])
		if !strings.HasPrefix(string(line), prefix) || line[len(line)-1] != '\n' ||
			!lowerHex(reply, 32) || reply == c.challenge {
			return errors.New("invalid wire reply")
		}
		c.challenge = reply
		// Allow the final ACK to drain before the harness resets the UART.
		time.Sleep(50 * time.Millisecond)
		return nil
	}
	return fmt.Errorf("wire timeout waiting for %q", prefix)
}
