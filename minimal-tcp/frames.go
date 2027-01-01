// Tie every input to the independent SYN and challenges in a capstone capture.
// Existing capstone.verify separately checks TCP checksums, stream delivery,
// CPU ownership, physical samples and all prescribed fault injections.
package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

func must(err error) {
	if err != nil {
		panic(err)
	}
}
func require(ok bool, msg string) {
	if !ok {
		panic(msg)
	}
}
func file(path string) []byte {
	b, err := os.ReadFile(filepath.Join(os.Args[1], path))
	must(err)
	return b
}
func decode(s string) []byte { b, e := hex.DecodeString(s); must(e); return b }
func main() {
	var native struct{ Frames [][]any }
	var trace struct {
		Packets [][]any
		Samples [][]any
	}
	must(json.Unmarshal(file("native.json"), &native))
	must(json.Unmarshal(file("observer.json"), &trace))
	require(len(native.Frames) == 100 && len(trace.Samples) == 101, "frame count")
	syn := decode(trace.Packets[0][3].(string))
	be, le := binary.BigEndian, binary.LittleEndian
	isn, port := be.Uint32(syn[24:]), be.Uint16(syn[20:])
	require(port != 0 && syn[33] == 2, "opening SYN")
	var requests, reports []string
	for _, line := range strings.Split(string(file("peer.log")), "\n") {
		fields := strings.Fields(line)
		if len(fields) == 0 {
			continue
		}
		switch fields[0] {
		case "witness-tx", "flight-tx":
			requests = append(requests, fields[2])
		case "flight-rx":
			reports = append(reports, fields[2]+"\n")
		}
	}
	require(len(requests) == 101 && len(reports) == 101, "peer record count")
	sum := sha256.New()
	for i, row := range native.Frames {
		g := uint32(i + 1)
		h := decode(row[2].(string))
		require(len(h) == 460 && le.Uint32(h) == g, "epoch")
		digest := sha256.Sum256(h[:428])
		require(bytes.Equal(h[428:], digest[:]), "state seal")
		require(le.Uint16(h[116:]) == port && le.Uint32(h[112:]) == isn+40+32*g, "client header")
		require(le.Uint32(h[108:]) == (isn^0x74637031)+1+69*g, "sender cursor")
		require(string(h[119:151]) == requests[i] && string(h[333:365]) == requests[i+1], "request mismatch")
		require(string(h[264:333]) == reports[i], "report mismatch")
		sum.Write(h)
		fmt.Println(row[2])
	}
	// Show the actual lost segments and their byte-for-byte payload retries.
	// For server losses, the resend must follow inspection of the successor.
	drops := 0
	for i, p := range trace.Packets {
		if p[2] != "drop" {
			continue
		}
		drops++
		pkt := decode(p[3].(string))
		payload := pkt[20+4*int(pkt[32]>>4):]
		seq := be.Uint32(pkt[24:])
		matched := false
		for _, q := range trace.Packets[i+1:] {
			if q[1] != p[1] || q[2] == "drop" {
				continue
			}
			retry := decode(q[3].(string))
			if be.Uint32(retry[24:]) != seq || !bytes.Equal(payload, retry[20+4*int(retry[32]>>4):]) {
				continue
			}
			if p[1] == "s" {
				require(bytes.Equal(pkt, retry), "unequal server resend")
				n := int((seq-((isn^0x74637031)+1))/69) + 1
				require(n >= 1 && n <= 100 && q[0].(float64) >= trace.Samples[n][9].(float64), "premature retry")
			}
			matched = true
			break
		}
		require(matched, "drop without retransmission")
	}
	require(drops == 8, "loss count")
	fmt.Fprintf(os.Stderr, "%s port=%d isn=%08x drops=%d retransmitted=%d full_sha256=%x\n", os.Args[1], port, isn, drops, drops, sum.Sum(nil))
}
