// The single worker survives the root switch without a checkpoint restore.
package main

import (
	"fmt"
	"io"
	"net"
	"os"
	"syscall"
	"time"

	ccm "github.com/freecomputation/theseus-ccm"
)

func require(ok bool) {
	if !ok {
		panic("worker invariant")
	}
}

func main() {
	require(os.Getppid() == 1 && os.Getenv("THESEUS_LAB") == "roots")
	p, err := ccm.Decode([]byte{1, 0, 3, 232, 1, 1, 0, 1, 2, 2, 0, 0, 4, 3, 2, 0, 3, 0, 1, 0, 5, 0, 0, 2, 7, 0, 0, 0})
	require(err == nil)
	var id [16]byte
	for i := range id {
		id[i] = byte(i * 17)
	}
	state := p.Start(id)
	c, err := net.DialTimeout("tcp4", "127.0.0.1:9090", 10*time.Second)
	require(err == nil)
	defer c.Close()
	require(c.SetDeadline(time.Now().Add(60*time.Second)) == nil)
	var cmd [1]byte
	for n := 1; n <= 6; n++ {
		_, err := io.ReadFull(c, cmd[:])
		require(err == nil && int(cmd[0]) == n)
		phase := "a"
		if n > 3 {
			phase = "b"
		}
		data, err := os.ReadFile("/etc/os-release")
		require(err == nil && string(data) == "ID=theseus-"+phase+"\n")
		var st syscall.Stat_t
		require(syscall.Stat("/", &st) == nil)
		budget := uint64(777)
		if n == 6 {
			budget = 10000
		}
		state, err = p.Advance(state, budget)
		require(err == nil && state.Halted() == (n == 6))
		fmt.Printf("worker %d pid=%d phase=%s root=%d steps=%d\n", n, os.Getpid(), phase, st.Dev, state.Steps())
		raw := state.Snapshot()
		count, err := c.Write(raw[:])
		require(err == nil && count == len(raw))
	}
}
