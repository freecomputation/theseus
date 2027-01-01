// Drive each disposable VM over COM1. QMP is read-only with respect to
// the guest. The expected machine is independent of both Rust modules.
package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"math/bits"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"
)

func must(err error) {
	if err != nil {
		panic(err)
	}
}
func verify(ok bool, format string, a ...any) {
	if !ok {
		panic(fmt.Sprintf(format, a...))
	}
}
func file(p string) []byte { v, e := os.ReadFile(p); must(e); return v }
func zero(v []byte) bool {
	for _, x := range v {
		if x != 0 {
			return false
		}
	}
	return true
}

var le = binary.LittleEndian

type monitor struct {
	net.Conn
	src *json.Decoder
	dst *json.Encoder
}

func connect(sock string) *monitor {
	c, e := net.DialTimeout("unix", sock, 3*time.Second)
	must(e)
	m := &monitor{c, json.NewDecoder(c), json.NewEncoder(c)}
	var hello map[string]any
	must(m.src.Decode(&hello))
	verify(hello["QMP"] != nil, "no greeting")
	m.call("qmp_capabilities", map[string]any{})
	return m
}
func (m *monitor) call(name string, args map[string]any) any {
	must(m.SetDeadline(time.Now().Add(5 * time.Second)))
	must(m.dst.Encode(map[string]any{"execute": name, "arguments": args}))
	for {
		var msg map[string]any
		must(m.src.Decode(&msg))
		if msg["event"] != nil {
			continue
		}
		v, ok := msg["return"]
		verify(ok, "QMP %s: %v", name, msg)
		return v
	}
}
func (m *monitor) dump(addr uint32, size int, path string) []byte {
	m.call("pmemsave", map[string]any{"val": addr, "size": size, "filename": path})
	v := file(path)
	verify(len(v) == size, "short dump")
	return v
}
func number(s string) uint32 { x, e := strconv.ParseUint(s, 16, 32); must(e); return uint32(x) }

var regs = regexp.MustCompile(`\b(EIP|ESP|CR[034])=([0-9a-fA-F]+)`)

func (m *monitor) inspect(dir string, k uint32, task [9]uint32, raw uint32, code []byte) {
	base := uint32(0x200000) * (k + 1)
	pd := base + 0x11000
	region := func(x uint32) bool { return x >= base && x < base+0x80000 }
	st := m.call("human-monitor-command", map[string]any{"command-line": "info registers"}).(string)
	reg := map[string]uint32{}
	for _, pair := range regs.FindAllStringSubmatch(st, -1) {
		reg[pair[1]] = number(pair[2])
	}
	verify(len(reg) == 5 && region(reg["EIP"]) && reg["EIP"] < base+0x10000 && region(reg["ESP"]) && reg["ESP"] > base+0x30000 && reg["CR0"]>>31 == 1 && reg["CR3"] == pd && (reg["CR4"]>>4)&1 == k, "wrong CPU context: %s", st)
	dump := filepath.Join(dir, "sample")
	old := m.dump(0x600000-base, 0x80000, dump)
	verify(zero(old), "inactive image, stack or data survived g=%d", task[0])
	v := m.dump(base, 0x80000, dump)
	verify(len(code) == 0x10000, "wrong image size")
	for j, b := range code {
		if v[j] != b {
			panic(fmt.Sprintf("image mismatch at %#x, expected %x, found %x", j, code[j], v[j]))
		}
	}
	verify(zero(v[0x10000:0x11000]), "inbox retained")
	frame := 0x20000 + k*0xf000
	word := func(i uint32) uint32 { return le.Uint32(v[i:]) }
	verify(word(0x17000) == 1<<(15*k), "allocation bitmap")
	verify(word(0x11010)&^0x60 == base+0x16003 && word(0x16000)&^0x60 == base+frame+3, "task mapping")
	for i := uint32(0); i < 4; i++ {
		want := pd + 4096*(i+1) + 3
		if k == 1 {
			want = i<<22 | 0x83
		} else {
			for j := uint32(0); j < 1024; j++ {
				verify(word(0x12000+4096*i+j*4)&^0x60 == i<<22|j<<12|3, "identity map")
			}
		}
		verify(word(0x11000+4*i)&^0x60 == want, "PDE %d", i)
	}
	for i, w := range task {
		verify(word(frame+uint32(i)*4) == w, "live task[%d] expected %x", i, w)
	}
	verify(word(frame+36) == raw, "driver state %d vs %d", word(frame+36), raw)
}

type state [9]uint32

// Arithmetic loop specification. Each four-step body adds, XORs,
// subtracts, then branches. 4003 is the halt, with PC left at 6.
func (s *state) advance(request uint32) {
	s[8] = bits.RotateLeft32(s[8], 5) ^ (request + s[0])
	s[0]++
	target := s[0] * 40
	if target > 4003 {
		target = 4003
	}
	for s[1] < target {
		t := s[1]
		s[1]++
		switch t {
		case 0:
			s[4] = 1000
			s[2] = 1
		case 1:
			s[5] = 1
			s[2] = 2
		case 4002:
			s[3] = 1
		default:
			switch (t - 2) % 4 {
			case 0:
				s[6] += s[4]
				s[2] = 3
			case 1:
				s[7] ^= s[6]
				s[2] = 4
			case 2:
				s[4]--
				s[2] = 5
			case 3:
				s[2] = 2
				if s[4] == 0 {
					s[2] = 6
				}
			}
		}
	}
}
func (s state) write(disk []byte, request, sector uint32) {
	off := (8 + sector) * 512
	word := s[0]*0x01010101 ^ s[6] ^ s[8] ^ request ^ sector*0x9e3779b9
	for j := uint32(0); j < 128; j++ {
		le.PutUint32(disk[off+4*j:], bits.RotateLeft32(word, int(j))^j)
	}
}
func line(sc *bufio.Scanner, name string, want ...uint32) {
	if !sc.Scan() {
		must(sc.Err())
		panic("EOF awaiting " + name)
	}
	fields := strings.Fields(sc.Text())
	verify(len(fields) == 1+len(want) && fields[0] == name, "expected %s, got %q", name, sc.Text())
	for i, x := range want {
		verify(len(fields[i+1]) == 8 && number(fields[i+1]) == x, "expected %s field %d = %x, got %q", name, i, x, sc.Text())
	}
}

// Query the top-level IDE backend. Use deltas so firmware probes do not
// count toward the task. Compare every byte again on the host after flush.
func (m *monitor) ioStats() (uint64, uint64) {
	rows := m.call("query-blockstats", map[string]any{}).([]any)
	for _, r := range rows {
		item := r.(map[string]any)
		if item["device"] == "scratch" {
			stat := item["stats"].(map[string]any)
			return uint64(stat["rd_bytes"].(float64)), uint64(stat["wr_bytes"].(float64))
		}
	}
	panic(fmt.Sprintf("missing scratch disk %v", rows))
}

// A 47-bit body indexes reports within a phase. A 48-bit body indexes
// all reports together. The frame width counts every transmitted bit.
type frameProfile struct {
	family string
	body   uint32
	width  uint32
	repair bool
}

func profile(boot string) frameProfile {
	switch boot {
	case "shieldab", "shieldba", "hole", "far", "alias":
		return frameProfile{"shield", 48, 48, false}
	case "mendab", "mendba":
		return frameProfile{"mend", 48, 48, true}
	case "wideab", "wideba", "wdouble", "wmixed", "wpadding":
		return frameProfile{"wide", 48, 49, false}
	case "healab", "healba":
		return frameProfile{"heal", 48, 49, true}
	case "phaseab", "phaseba", "pdouble", "pmixed", "shift":
		return frameProfile{"phase", 47, 48, false}
	case "pairab", "pairba":
		return frameProfile{"pair", 47, 48, true}
	case "sideab", "sideba", "sdouble":
		return frameProfile{"side", 47, 48, false}
	case "fixab", "fixba":
		return frameProfile{"fix", 47, 48, true}
	case "skewab", "skewba", "joint", "jointpar":
		return frameProfile{"skew", 47, 48, false}
	case "bareab", "bareba", "collision":
		return frameProfile{"bare", 47, 48, false}
	case "blindab", "blindba":
		return frameProfile{"blind", 47, 48, true}
	case "guardab", "guardba":
		return frameProfile{"guard", 47, 49, false}
	case "guardfixab", "guardfixba":
		return frameProfile{"guardfix", 47, 49, true}
	case "guardbadab", "guardbadba", "guarddouble", "guardmixed", "guardpad":
		return frameProfile{"guardbad", 47, 49, false}
	case "guardbothab", "guardbothba":
		return frameProfile{"guardboth", 47, 49, true}
	}
	return frameProfile{}
}

// Enumerate the reachable (generation, cursor) pairs in generation order.
// At cut g a second sector could have been requested 0..g times.
func (f frameProfile) rank(g, cursor, stream uint32) uint64 {
	verify(g >= 1 && g <= 100 && cursor < 8, "invalid shield coordinates")
	var prior uint32
	for i := uint32(1); i < g; i++ {
		if f.body == 48 || i%2 == g%2 {
			prior += min(i+1, 8)
		}
	}
	r := (cursor - g) & 7
	limit := uint32(779)
	if f.body == 47 {
		limit = [2]uint32{391, 388}[g%2]
	}
	verify(r < min(g+1, 8) && prior+r < limit, "unreachable cursor at %d", g)
	return uint64(prior+r)<<32 | uint64(stream)
}

// Number the wires from 1, least significant first. Compute even parity
// over each independent subset rather than decoding the guest's word.
func (f frameProfile) encode(rank uint64) uint64 {
	var word uint64
	for p := 1; p <= int(f.body); p++ {
		if p&(p-1) != 0 {
			word |= (rank & 1) << (p - 1)
			rank >>= 1
		}
	}
	verify(rank == 0, "shield rank overflow")
	for check := 1; check <= 32; check <<= 1 {
		var group uint64
		for p := 1; p <= int(f.body); p++ {
			if p&check != 0 {
				group |= 1 << (p - 1)
			}
		}
		if bits.OnesCount64(word&group)%2 != 0 {
			word |= 1 << (check - 1)
		}
	}
	if f.width > f.body && bits.OnesCount64(word)%2 != 0 {
		word |= 1 << f.body
	}
	return word
}

func (f frameProfile) side() bool {
	return f.family == "side" || f.family == "fix" || f.family == "skew"
}

func (f frameProfile) split() bool {
	return f.family == "bare" || f.family == "blind" || strings.HasPrefix(f.family, "guard")
}

func (f frameProfile) wrongStart() bool {
	return f.family == "blind" || f.family == "guardbad" || f.family == "guardboth"
}

const low47 = 1<<47 - 1
const low48 = 1<<48 - 1

// Insert the receiver's configured hint into the omitted data position.
// The wire uses index 48 for the overall parity bit and 49 denotes a
// correction to the hint. Both are distinct from their virtual indices.
func (f frameProfile) checkSide(boot string, wire uint64, sender, start, want uint32) uint32 {
	receiver := sender ^ 1
	if f.family == "skew" {
		start ^= 1
	}
	hint := uint64(receiver ^ start)
	word := wire&low47 | hint<<47 | wire>>47<<48
	var syndrome uint32
	for w := word & low48; w != 0; w &= w - 1 {
		syndrome ^= uint32(bits.TrailingZeros64(w) + 1)
	}
	odd := bits.OnesCount64(word)%2 != 0
	switch boot {
	case "sdouble", "joint", "jointpar":
		expected := map[string]uint32{"sdouble": 3, "joint": 51, "jointpar": 48}
		verify(!odd && syndrome == expected[boot], "wrong double syndrome %s: %d", boot, syndrome)
		return 0
	}
	if odd {
		switch syndrome {
		case 0:
			syndrome = 48
		case 48:
			syndrome = 49
		}
	}
	verify(odd == (want != 0) && syndrome == want, "hint/frame syndrome %d want %d", syndrome, want)
	return want
}

// Compute the syndrome without the receiver's estimate. In six bytes the
// XOR of all wire bits predicts the missing phase. A single wire fault
// reverses that prediction and adds column 48 to the error syndrome.
func (f frameProfile) checkSplit(boot string, wire uint64, sender, start, g, want uint32) uint32 {
	if boot == "guardpad" {
		verify(wire>>49 == 1, "missing seventh-byte padding fault")
		return 0
	}
	verify(wire>>f.width == 0, "nonzero split padding")
	phase := uint32(wire >> 48)
	odd := bits.OnesCount64(wire)%2 != 0
	if f.width == 48 && odd {
		phase = 1
	}
	syndrome := 48 * phase
	for w := wire & low47; w != 0; w &= w - 1 {
		syndrome ^= uint32(bits.TrailingZeros64(w) + 1)
	}
	var pos uint32
	if f.width == 48 {
		if syndrome != 0 {
			phase ^= 1
			pos = syndrome ^ 48
			if pos == 0 {
				pos = 48
			}
		}
	} else if odd {
		pos = syndrome
		switch syndrome {
		case 0:
			pos = 48 // Overall parity.
		case 48:
			pos = 49 // Appended phase.
			phase ^= 1
		}
	} else if boot == "guarddouble" || boot == "guardmixed" {
		expected := map[string]uint32{"guarddouble": 48, "guardmixed": 51}
		verify(syndrome == expected[boot], "wrong guard syndrome %d", syndrome)
		return 0
	} else {
		verify(syndrome == 0, "unexpected frame pair")
	}
	verify(pos == want, "split position %d want %d", pos, want)
	if f.wrongStart() {
		start ^= 1
	}
	if boot == "collision" && g == 1 {
		g++ // False correction moves the first odd report to the even phase.
	}
	verify(phase == g%2, "split phase %d at generation %d", phase, g)
	hint := sender ^ 1 ^ start
	if phase != hint {
		pos |= 0x80
	}
	return pos
}

func (m *monitor) checkShield(dir, boot string, f frameProfile, sender, start, g, cursor, stream uint32) uint32 {
	rank := f.rank(g, cursor, stream)
	var code uint64
	if f.side() || f.split() {
		// The guard profiles append the omitted bit to the six-byte frame.
		word := profile("wideab").encode(rank | uint64(g&1)<<41)
		verify(word>>47&1 == uint64(g&1), "missing systematic phase bit")
		code = word&low47 | word>>48<<47
		if f.width == 49 {
			code |= uint64(g&1) << 48
		}
	} else {
		code = f.encode(rank)
	}
	var position uint32
	switch {
	case f.repair:
		position = (g-1)%f.width + 1
		code ^= 1 << (position - 1)
	case boot == "collision" && g == 1:
		code ^= 1<<15 | 1<<31
		position = 48
	case boot == "guarddouble":
		code ^= 1<<15 | 1<<31
	case boot == "guardmixed":
		code ^= 4 | 1<<48
	case boot == "sdouble":
		code ^= 3
	case boot == "joint":
		code ^= 4
	case boot == "jointpar":
		code ^= 1 << 47
	case f.family == "skew":
		position = 49
	case boot == "hole":
		code = f.encode(779 << 32)
	case boot == "far":
		code ^= 1<<15 | 1<<32
		position = 49
	case boot == "alias" && g == 1:
		code ^= 3
		position = 3
	case boot == "wdouble" || boot == "pdouble":
		code ^= 3
	case boot == "wmixed" || boot == "pmixed":
		code ^= 4 | 1<<f.body
	case boot == "wpadding" || boot == "guardpad":
		code ^= 1 << 49
	}
	verify(zero(m.dump(0x200000+0x200000*sender, 0x80000, filepath.Join(dir, "old"))), "old slot at cut %d", g)
	verify(zero(m.dump(0xa00000, 16, filepath.Join(dir, "prior"))), "prior state at cut %d", g)
	mail := m.dump(0x410000-0x200000*sender, 4096, filepath.Join(dir, "mail"))
	n := (f.width + 7) / 8
	wire := le.Uint64(mail)
	verify(wire == code && zero(mail[n:]), "shield frame %s cut %d: %x want %x", boot, g, mail[:n], code)
	if f.side() {
		return f.checkSide(boot, wire, sender, start, position)
	}
	if f.split() {
		return f.checkSplit(boot, wire, sender, start, g, position)
	}
	var syndrome uint32
	mask := uint64(1)<<f.body - 1
	for w := wire & mask; w != 0; w &= w - 1 {
		syndrome ^= uint32(bits.TrailingZeros64(w) + 1)
	}
	if f.width > f.body {
		// Bits outside the code must be zero, including in the seventh byte.
		if boot == "wpadding" {
			verify(wire>>f.width == 1, "missing padding fault")
			return 0
		}
		verify(wire>>f.width == 0, "nonzero padding")
		odd := bits.OnesCount64(wire)%2 != 0
		if boot == "wdouble" || boot == "pdouble" || boot == "wmixed" || boot == "pmixed" {
			verify(!odd && syndrome == 3, "unexpected double-fault syndrome")
			return 0
		}
		if odd && syndrome == 0 {
			syndrome = f.width
		}
		verify(odd == f.repair, "unexpected overall parity")
	}
	verify(syndrome == position, "unexpected syndrome %d at cut %d", syndrome, g)
	return position
}

func imageName(boot string, lazy bool) string {
	if lazy {
		return "lazy" + boot
	}
	return boot
}

func trial(root, mode string, start uint32, swap, bad bool) string {
	dir := filepath.Join(root, mode)
	must(os.Mkdir(dir, 0700))
	disk := bytes.Repeat([]byte{0xa5}, 1<<20)
	drive := filepath.Join(dir, "disk.raw")
	must(os.WriteFile(drive, disk, 0600))
	sock := filepath.Join(dir, "qmp")
	ctx, cancel := context.WithTimeout(context.Background(), 90*time.Second)
	defer cancel()
	prefix := ""
	stress := strings.HasPrefix(mode, "stress-")
	sweep := strings.HasPrefix(mode, "sweep-")
	boot := strings.TrimPrefix(strings.TrimPrefix(mode, "stress-"), "sweep-")
	lazy := strings.HasPrefix(boot, "lazy")
	boot = strings.TrimPrefix(boot, "lazy")
	alter := boot == "oneflip"
	if alter {
		boot = "packab"
	}
	capacity := 400
	switch boot {
	case "fitab", "fitba":
		capacity = 344
	case "edgeab", "edgeba":
		capacity = 205
	case "spanab", "spanba":
		capacity = 204
	case "limited", "ringab", "ringba", "dirty":
		capacity = 4
	}
	recycle := strings.HasPrefix(boot, "ring") || boot == "dirty"
	frame := profile(boot)
	shield := frame.family != ""
	if shield {
		prefix = frame.family
	}
	dense := strings.HasPrefix(boot, "pack") || capacity < 400
	live := dense || strings.HasPrefix(boot, "disk") || boot == "flip" || boot == "spoiled"
	if live {
		prefix = "disk"
	}
	if dense {
		prefix = "pack"
		if capacity < 400 && !bad {
			prefix = boot[:len(boot)-2]
		}
	}
	if recycle {
		prefix = "ring"
	}
	beta := prefix + "ba.bin"
	if alter {
		beta = "oneflip.bin"
	}
	if strings.HasPrefix(mode, "short") || strings.HasPrefix(mode, "wrong") {
		prefix = "short"
		beta = "shortba.bin"
	}
	alpha := prefix + "ab.bin"
	if mode == "shift" {
		// Boot an A-first image. Both replacement templates expect B first.
		// Leave the frame entirely intact and use the ordinary decoders.
		boot, alpha, beta = "phaseab", "phaseab2.bin", "phaseba2.bin"
	} else if frame.body == 47 && start == 1 {
		alpha, beta = prefix+"ab2.bin", prefix+"ba2.bin"
		boot += "2"
	}
	if lazy {
		alpha = "lazy" + alpha
		beta = "lazy" + beta
	}
	q := exec.CommandContext(ctx, os.Args[1], "-machine", "pc", "-accel", "tcg", "-cpu", "max", "-m", "64M", "-smp", "1", "-display", "none", "-nic", "none", "-no-reboot", "-monitor", "none", "-serial", "stdio", "-qmp", "unix:"+sock+",server=on,wait=off", "-device", "isa-debug-exit,iobase=0xf4,iosize=4", "-drive", "file="+drive+",format=raw,if=ide,index=0,id=scratch", "-kernel", filepath.Join(root, imageName(boot, lazy)+".elf"), "-device", "loader,file="+root+"/"+alpha+",addr=0x800000,force-raw=on", "-device", "loader,file="+root+"/"+beta+",addr=0x900000,force-raw=on")
	q.Stderr = os.Stderr
	in, e := q.StdinPipe()
	must(e)
	out, e := q.StdoutPipe()
	must(e)
	sc := bufio.NewScanner(out)
	must(q.Start())
	var m *monitor
	var s state
	var cursor, raw, commands, sectors, changes uint32
	var totalBits, extra, wraps, released uint32
	var inspected, corrections, hints, extraReads uint32
	var positions, lastRead, lastWrite uint64
	if recycle {
		line(sc, "exercised", 3072)
	}
	var cuts []string
	label := "reference"
	pool := bytes.Repeat([]byte{0xa5}, capacity+4)
	var fields [][]string
	if dense || sweep {
		all := strings.Split(strings.TrimSpace(string(file("exchange/widths.csv"))), "\n")
		verify(len(all) == 301, "width fixture")
		begin := 1
		if stress {
			begin = 101
		}
		if sweep {
			begin = 201
		}
		for _, row := range all[begin : begin+100] {
			fields = append(fields, strings.Split(row, ","))
		}
	}
	if live && !bad && mode != "flip" && !sweep {
		all := strings.Split(strings.TrimSpace(string(file("exchange/live.csv"))), "\n")
		verify(len(all) == 201, "live fixture length")
		cuts = all[1:101]
		if stress {
			label = "stress"
			cuts = all[101:]
		}
	}
	var trace strings.Builder
	fmt.Fprintln(&trace, "generation,input,cmd,steps,pc,halt,r0,r1,r2,r3,stream,sector,next")
	k := start
	image := file(filepath.Join(root, imageName(boot, lazy)+".bin"))
	rnd := uint32(0x9a3145b7)
	plan := uint32(0x73afc518)
	for g := uint32(0); g <= 100; g++ {
		if bad && g == 1 {
			line(sc, "reject", 1)
			break
		}
		line(sc, "ready", k, g, s[8], cursor, 0x220000+0x20f000*k, 0x211000+0x200000*k)
		if m == nil {
			m = connect(sock)
			defer m.Close()
		}
		m.inspect(dir, k, s, raw, image)
		if live {
			prior := m.dump(0xa00000, 8, filepath.Join(dir, "prior"))
			pos := uint32(0)
			if dense {
				pos = totalBits
			}
			if recycle {
				pos &= 31
				pool = bytes.Repeat([]byte{0xa5}, 8)
				check := m.dump(0xa00008, 8, filepath.Join(dir, "free"))
				verify(bytes.Equal(check, pool), "ring not free at %d", g)
				if g != 0 {
					released++
				}
			}
			verify(le.Uint32(prior) == pos<<10|g<<3|cursor && le.Uint32(prior[4:]) == s[8], "checkpoint %d", g)
		}
		rd, wr := m.ioStats()
		if shield {
			verify(zero(m.dump(0xa00000, 16, filepath.Join(dir, "prior"))), "prior state at ready %d", g)
			if g != 0 {
				verify(rd == lastRead && wr == lastWrite, "unexpected recovery I/O at ready %d", g)
			}
		}
		rnd ^= rnd << 13
		rnd ^= rnd >> 17
		rnd ^= rnd << 5
		plan = 1664525*plan + 1013904223
		cmd := plan >> 31
		if stress {
			rnd = []uint32{0, 0xffffffff, 0x80000000, 0x7fffffff, 0 - g, 1 - g, 0xaaaaaaaa, 0x55555555}[g%8]
			cmd = 1
			if g == 0 {
				cmd = 0
			}
		}
		if sweep && g < 100 {
			rnd = number(fields[g][2])
		}
		before := s[8]
		_, e := fmt.Fprintf(in, "%08x%x", rnd, cmd)
		must(e)
		s.advance(rnd)
		for j := uint32(0); j <= cmd; j++ {
			s.write(disk, rnd, (cursor+j)%8)
		}
		n := 1 + cmd
		if k == 1 && cursor < 7 {
			n = 1
		}
		sectors += 1 + cmd
		commands += n
		next := (cursor + 1 + cmd) % 8
		line(sc, "done", append(s[:], cursor, next, n, n)...)
		if shield && g < 100 {
			line(sc, "sealed")
			position := m.checkShield(dir, boot, frame, k, start, g+1, next, s[8])
			inspected++
			lastRead, lastWrite = m.ioStats()
			size := uint64(1+cmd) * 512
			verify(lastRead-rd == size && lastWrite-wr == size, "unexpected I/O at sealed cut %d", g+1)
			verify(bytes.Equal(file(drive), disk), "sealed disk at cut %d", g+1)
			_, e = fmt.Fprint(in, "b")
			must(e)
			if lazy {
				var fetch uint32
				if bad || position&127 != 0 {
					fetch = 1
				}
				if position&127 == 49 {
					fetch = 0
					position &= 128
				}
				line(sc, "extra", fetch)
				extraReads += fetch
			}
			if bad {
				line(sc, "reject", 1)
				break
			}
			line(sc, "corrected", position)
			if frame.split() && position&0x80 != 0 {
				hints++
				position &^= 0x80
			}
			if frame.side() && position == 49 {
				hints++
			} else if position != 0 {
				corrections++
				positions |= 1 << (position - 1)
			}
		}
		if mode == "spoiled" {
			s.write(disk, rnd^1, cursor)
			line(sc, "reject", 1)
			break
		}
		var recoveryBytes uint64
		if live && g < 100 {
			x := rnd
			if mode == "flip" && g == 0 || alter && g == 1 {
				x ^= 1 << 31
			}
			y := x ^ (x + g)
			width := uint32(32 - bits.OnesCount32(y&0x7fffffff))
			mask := ^y | 0x80000000
			var packed uint32
			for mask != 0 {
				i := bits.Len32(mask) - 1
				packed = packed<<1 | (x>>i)&1
				mask ^= 1 << i
			}
			if dense {
				line(sc, "sealed")
				verify(zero(m.dump(0x200000+0x200000*k, 0x80000, filepath.Join(dir, "old"))), "former slot")
				verify(zero(m.dump(0x410000-0x200000*k, 4096, filepath.Join(dir, "mail"))), "legacy inbox")
				startBit := totalBits
				if recycle {
					startBit &= 31
					if !bad && startBit+width > 32 {
						wraps++
					}
					if mode == "dirty" {
						pool[0] ^= 1
					}
				}
				head := startBit<<10 | g<<3 | cursor
				if !bad {
					row := fields[g]
					verify(row[3] == fmt.Sprint(totalBits) && row[4] == fmt.Sprint(width) && row[2] == fmt.Sprintf("%08x", rnd), "width fixture %d", g)
					head |= 1<<31 | cmd<<30
					for i := uint32(0); i < width; i++ {
						pos := startBit + i
						if recycle {
							pos &= 31
						}
						mask := byte(1 << (pos % 8))
						pool[pos/8] &^= mask
						if packed>>i&1 != 0 {
							pool[pos/8] |= mask
						}
					}
				}
				data := m.dump(0xa00000, capacity+12, filepath.Join(dir, "sealed"))
				verify(le.Uint32(data) == head && le.Uint32(data[4:]) == before && bytes.Equal(data[8:], pool), "physical stream %s cut %d", mode, g+1)
				_, e = fmt.Fprint(in, "b")
				must(e)
				if bad {
					line(sc, "reject", 1)
					break
				}
			}
			first := le.Uint32(disk[(8+cursor)*512:])
			line(sc, "recover", g+1, first, y, width, packed, x)
			if cuts != nil {
				row := fmt.Sprintf("%s,%d,%d,%08x,%08x,%d,%08x,%08x,%08x", label, g+1, cursor, first, y, width, packed, x, s[8])
				verify(cuts[g] == row, "live fixture mismatch %s", row)
			}
			totalBits += width
			extra++
			recoveryBytes = 512
		}
		if !bad {
			rd2, wr2 := m.ioStats()
			size := uint64((1 + cmd) * 512)
			verify(rd2-rd == size+recoveryBytes && wr2-wr == size, "step %d disk counts %d/%d want %d", g, rd2-rd, wr2-wr, size)
		}
		verify(bytes.Equal(file(drive), disk), "disk contents at g=%d", g)
		if g == 100 {
			_, e := fmt.Fprint(in, "f")
			must(e)
		}
		fmt.Fprintf(&trace, "%d,%08x,%d,%d,%d,%d,%d,%d,%d,%d,%08x,%d,%d\n", s[0], rnd, cmd, s[1], s[2], s[3], s[4], s[5], s[6], s[7], s[8], cursor, next)
		if alter && g == 1 {
			s[8] ^= 1 << 31
		}
		cursor = next
		raw = 2*cursor + cmd
		if g == 0 {
			// Track a separately specified wrong history so that we can
			// require the exact divergent output, not just a crash.
			switch mode {
			case "wrongword", "flip":
				s[8] ^= 1 << 31
			case "wrongcursor":
				cursor = 2
			case "shift", "collision":
				// Rank prefix zero means (1,1) at odd cuts and (2,2) at
				// even ones. Reconstruct the predicted wrong arithmetic
				// state without sending a request or changing the disk.
				verify(cursor == 1 && next == 1 && cmd == 0, "shift prefix")
				saved := s[8]
				s.advance(0)
				s[8] = saved
				cursor = 2
				g++ // The next ready is now 2, not 1.
			case "alias":
				// Parity bits 1 and 2 induce correction of data bit 3.
				s[8] ^= 1
			}
		}
		if swap && !bad && g < 100 {
			k ^= 1
			changes++
			raw = 2 * cursor
			image = file(filepath.Join(root, []string{alpha, beta}[k]))
		}
	}
	verify(!sc.Scan(), "extra serial output %q", sc.Text())
	must(sc.Err())
	err := q.Wait()
	status := 33
	if bad {
		status = 35
	} else {
		verify(s[6] == 500500 && s[1] == 4003 && s[3] == 1, "incomplete")
	}
	verify(err != nil && q.ProcessState.ExitCode() == status, "unexpected exit %v", err)
	verify(bytes.Equal(file(drive), disk), "disk mismatch, including outside scratch sectors")
	if shield {
		switch {
		case bad:
			verify(inspected == 1 && changes == 0 && corrections == 0 && hints == 0, "rejection count")
		case lazy && frame.repair:
			verify(corrections == 98 && positions == low48, "lazy coverage")
		case frame.repair:
			verify(corrections == 100 && positions == (1<<frame.width)-1, "single-bit coverage")
		case boot == "alias":
			verify(corrections == 1 && positions == 4, "alias correction")
		case boot == "collision":
			verify(corrections == 1 && positions == 1<<47, "collision correction")
		default:
			verify(corrections == 0, "clean frame changed")
		}
		expected := uint32(100)
		if mode == "shift" || mode == "collision" {
			expected = 99
		}
		verify(bad || inspected == expected && changes == expected, "shield handoff count")
		if frame.split() {
			wantHints := uint32(0)
			if frame.wrongStart() || mode == "collision" {
				wantHints = changes
			}
			verify(hints == wantHints, "split hint count %d want %d", hints, wantHints)
			if lazy {
				fmt.Printf("LAZY %s inspected=%d accepted=%d extra_reads=%d repaired=%d disagreements=%d exit=%d disk=%x\n", mode, inspected, changes, extraReads, corrections, hints, status, sha256.Sum256(disk))
				return trace.String()
			}
			fmt.Printf("SPLIT %s inspected=%d accepted=%d frame_corrected=%d hint_corrected=%d positions=%d frame_bits=%d frame_bytes=%d sectors=%d reads=%d writes=%d exit=%d disk=%x\n", mode, inspected, changes, corrections, hints, bits.OnesCount64(positions), frame.width, (frame.width+7)/8, sectors, commands, commands, status, sha256.Sum256(disk))
			return trace.String()
		}
		if frame.side() {
			wantHints := uint32(0)
			if frame.family == "skew" && !bad {
				wantHints = 100
			}
			verify(hints == wantHints, "hint coverage")
			fmt.Printf("SIDE %s inspected=%d accepted=%d frame_corrected=%d hint_corrected=%d positions=%d frame_bits=48 frame_bytes=6 sectors=%d reads=%d writes=%d exit=%d disk=%x\n", mode, inspected, changes, corrections, hints, bits.OnesCount64(positions), sectors, commands, commands, status, sha256.Sum256(disk))
			return trace.String()
		}
		if frame.width > frame.body {
			fmt.Printf("EXTENDED %s inspected=%d accepted=%d corrected=%d positions=%d frame_bits=%d frame_bytes=%d sectors=%d reads=%d writes=%d exit=%d disk=%x\n", mode, inspected, changes, corrections, bits.OnesCount64(positions), frame.width, (frame.width+7)/8, sectors, commands, commands, status, sha256.Sum256(disk))
			return trace.String()
		}
		fmt.Printf("SHIELD %s inspected=%d accepted=%d corrected=%d positions=%d frame_bytes=6 sectors=%d reads=%d writes=%d exit=%d disk=%x\n", mode, inspected, changes, corrections, bits.OnesCount64(positions), sectors, commands, commands, status, sha256.Sum256(disk))
		return trace.String()
	}
	if dense || sweep {
		if !dense {
			capacity = 0
		}
		if dense && !bad {
			want := uint32(2749)
			if stress {
				want = 1639
			}
			if sweep {
				want = 1632
			}
			verify(extra == 100 && totalBits == want, "packed length")
		}
		if recycle {
			verify(released == extra && (bad || wraps > 0), "ring accounting")
			fmt.Printf("RING %s accepted=%d retired=%d bits=%d allocation=%d split=%d exit=%d disk=%x\n", mode, extra, released, totalBits, capacity, wraps, status, sha256.Sum256(disk))
			return trace.String()
		}
		fmt.Printf("PACK %s accepted=%d bits=%d bytes=%d allocation=%d tail=%d exit=%d disk=%x\n", mode, extra, totalBits, (totalBits+7)/8, capacity, -totalBits&7, status, sha256.Sum256(disk))
		return trace.String()
	}
	if mode == "spoiled" {
		fmt.Printf("CONTROL spoiled impossible observation rejected exit=%d disk=%x\n", status, sha256.Sum256(disk))
		return trace.String()
	}
	if live {
		if !bad {
			verify(extra == 100 && (stress && totalBits == 1639 || !stress && totalBits == 2749), "recovery count or width")
		}
		fmt.Printf("RESIDUAL %s accepted=%d bits=%d recovery_bytes=%d disk=%x\n", mode, extra, totalBits, extra*512, sha256.Sum256(disk))
	}
	fmt.Printf("PASS %s generations=%d replacements=%d snapshots=%d sectors=%d writes=%d reads=%d exit=%d disk=%x\n", mode, s[0], changes, s[0], sectors, commands, commands, status, sha256.Sum256(disk))
	return trace.String()
}
func main() {
	root := os.Args[2]
	ref := trial(root, "a", 0, false, false)
	for i, name := range []string{"b", "ab", "ba", "shortab", "shortba"} {
		verify(trial(root, name, uint32(1-i%2), i > 0, false) == ref, "different trace %s", name)
	}
	trial(root, "fault", 0, true, true)
	base := strings.Split(strings.TrimSpace(ref), "\n")
	for _, mode := range []string{"wrongword", "wrongcursor"} {
		observed := strings.Split(strings.TrimSpace(trial(root, mode, 0, true, false)), "\n")
		verify(len(observed) == 102 && observed[1] == base[1], "control prefix")
		for i := 2; i <= 101; i++ {
			verify(observed[i] != base[i], "%s failed to diverge at %d", mode, i)
		}
		fmt.Printf("CONTROL %s first difference %s divergent=100\n", mode, observed[2])
	}
	for i, mode := range []string{"diskab", "diskba"} {
		verify(trial(root, mode, uint32(i), true, false) == ref, "live trace %s", mode)
	}
	stress := trial(root, "stress-a", 0, false, false)
	for i, mode := range []string{"stress-diskab", "stress-diskba"} {
		verify(trial(root, mode, uint32(i), true, false) == stress, "stress trace %s", mode)
	}
	flipped := strings.Split(strings.TrimSpace(trial(root, "flip", 0, true, false)), "\n")
	verify(len(flipped) == 102 && flipped[1] == base[1], "flip prefix")
	for i := 2; i <= 101; i++ {
		verify(flipped[i] != base[i], "flip failed to diverge at %d", i)
	}
	fmt.Printf("CONTROL flip first difference %s divergent=100\n", flipped[2])
	trial(root, "spoiled", 0, true, true)
	sweep := trial(root, "sweep-a", 0, false, false)
	for i, name := range []string{"packab", "packba"} {
		verify(trial(root, name, uint32(i), true, false) == ref, "reference packed")
		verify(trial(root, "stress-"+name, uint32(i), true, false) == stress, "stress packed")
		verify(trial(root, "sweep-"+name, uint32(i), true, false) == sweep, "sweep packed")
	}
	for i, order := range []string{"ab", "ba"} {
		verify(trial(root, "fit"+order, uint32(i), true, false) == ref, "tight reference")
		verify(trial(root, "stress-edge"+order, uint32(i), true, false) == stress, "tight stress")
		verify(trial(root, "sweep-span"+order, uint32(i), true, false) == sweep, "tight sweep")
	}
	changed := strings.Split(strings.TrimSpace(trial(root, "sweep-oneflip", 0, true, false)), "\n")
	want := strings.Split(strings.TrimSpace(sweep), "\n")
	verify(len(changed) == 102, "one-bit trace")
	for i := 1; i <= 101; i++ {
		verify((changed[i] == want[i]) == (i <= 2), "one-bit divergence %d", i)
	}
	trial(root, "limited", 0, true, true)
	for i, name := range []string{"ringab", "ringba"} {
		verify(trial(root, name, uint32(i), true, false) == ref, "reference ring")
		verify(trial(root, "stress-"+name, uint32(i), true, false) == stress, "stress ring")
		verify(trial(root, "sweep-"+name, uint32(i), true, false) == sweep, "sweep ring")
	}
	trial(root, "dirty", 0, true, true)
	checkFamily := func(family string) {
		for i, order := range []string{"ab", "ba"} {
			name := family + order
			verify(trial(root, name, uint32(i), true, false) == ref, "reference %s", name)
			verify(trial(root, "stress-"+name, uint32(i), true, false) == stress, "stress %s", name)
			verify(trial(root, "sweep-"+name, uint32(i), true, false) == sweep, "sweep %s", name)
		}
	}
	checkFamily("shield")
	checkFamily("mend")
	trial(root, "hole", 0, true, true)
	trial(root, "far", 0, true, true)
	alias := strings.Split(strings.TrimSpace(trial(root, "alias", 0, true, false)), "\n")
	verify(len(alias) == 102 && alias[1] == base[1], "alias prefix")
	for i := 2; i <= 101; i++ {
		verify(alias[i] != base[i], "alias failed to diverge at %d", i)
	}
	for _, family := range []string{"wide", "heal", "phase", "pair"} {
		checkFamily(family)
	}
	for _, boot := range []string{"wdouble", "wmixed", "wpadding", "pdouble", "pmixed"} {
		trial(root, boot, 0, true, true)
	}
	shift := strings.Split(strings.TrimSpace(trial(root, "shift", 0, true, false)), "\n")
	verify(len(shift) == 101 && shift[1] == base[1], "shift prefix")
	for i := 2; i <= 100; i++ {
		verify(strings.HasPrefix(shift[i], fmt.Sprintf("%d,", i+1)), "shift generation %d", i)
	}
	fmt.Printf("PHASE-CONTROL requests=%d first_changed_report=%s\n", len(shift)-1, shift[2])
	for _, family := range []string{"side", "fix", "skew"} {
		checkFamily(family)
	}
	for _, boot := range []string{"sdouble", "joint", "jointpar"} {
		trial(root, boot, 0, true, true)
	}
	for _, family := range []string{"bare", "blind", "guard", "guardfix", "guardbad", "guardboth"} {
		checkFamily(family)
	}
	for _, boot := range []string{"guarddouble", "guardmixed", "guardpad"} {
		trial(root, boot, 0, true, true)
	}
	collision := strings.Split(strings.TrimSpace(trial(root, "collision", 0, true, false)), "\n")
	verify(len(collision) == len(shift), "collision length")
	for i := range shift {
		verify(collision[i] == shift[i], "collision differs from shift at row %d", i)
	}
	fmt.Printf("SPLIT-CONTROL requests=%d first_changed_report=%s\n", len(collision)-1, collision[2])
	checkFamily("lazyguardbad")
	checkFamily("lazyguardboth")
	trial(root, "lazyguarddouble", 0, true, true)
	trial(root, "lazyguardmixed", 0, true, true)
	must(os.WriteFile(os.Args[3], []byte(ref), 0600))
}
