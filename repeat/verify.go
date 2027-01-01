// Reconstruct every cut independently of the Rust instruction loop.
// Usage from the repository root: go run repeat/verify.go repeat/results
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

func require(ok bool, message string) {
    if !ok { panic(message) }
}

func load(path string) []byte {
    b, err := os.ReadFile(path)
    if err != nil { panic(err) }
    return b
}

// After two initial instructions, each full group of four accumulates
// the remaining count, folds the sum into r3, decrements, and branches.
func expected(t int) [7]int {
    require(t >= 2 && t <= 4003, "outside fixture")
    f, phase := (min(t,4002)-2)/4, (min(t,4002)-2)%4
    sum := func(n int) int { return n*(2001-n)/2 }
    pc, halt := 2+phase, 0
    if f == 1000 { pc = 6 }
    if t == 4003 { halt = 1 }
    done, added, folded := f, f, f
    if phase >= 1 { added++ }
    if phase >= 2 { folded++ }
    if phase >= 3 { done++ }
    x := 0
    for i:=1; i<=folded; i++ { x ^= sum(i) }
    return [7]int{t,pc,halt,1000-done,1,sum(added),x}
}

func fields(t int) string {
    v := expected(t)
    return fmt.Sprintf("%d %d %d %d %d %d %d",v[0],v[1],v[2],v[3],v[4],v[5],v[6])
}

func checkSeeds() {
    program, err := hex.DecodeString("010003e8010100010202000004030200030001000500000207000000")
    require(err==nil,"program")
    for _,mode := range []string{"normal","missing","late"} {
        var cap struct {
            Nonce string
            Timeline [][]json.RawMessage
        }
        err := json.Unmarshal(load("fence/results/"+mode+".json"),&cap)
        require(err==nil,"archive json")
        steps := []int{777,1554,4003}
        for _,row := range cap.Timeline {
            var s string
            require(len(row)==3 && json.Unmarshal(row[2],&s)==nil,"archive row")
            if !strings.HasPrefix(s,"retirecpu-state ") { continue }
            parts:=strings.Fields(s)
            require(len(steps)>0 && len(parts)==3,"archive count")
            b,err:=hex.DecodeString(parts[2])
            require(err==nil && len(b)==136 && string(b[:8])=="TCCM0001","archive format")
            require(sha256.Sum256(program)==[32]byte(b[8:40]) && hex.EncodeToString(b[40:56])==cap.Nonce,"archive identity")
            require(sha256.Sum256(b[:104])==[32]byte(b[104:]),"archive checksum")
            v:=expected(steps[0])
            buf:=make([]byte,48)
            binary.BigEndian.PutUint64(buf,uint64(v[0]))
            binary.BigEndian.PutUint32(buf[8:],uint32(v[1]))
            binary.BigEndian.PutUint32(buf[12:],uint32(v[2]))
            for i,n:=range v[3:] { binary.BigEndian.PutUint64(buf[16+8*i:],uint64(n)) }
            require(bytes.Equal(b[56:104],buf),"archive execution state")
            steps=steps[1:]
        }
        require(len(steps)==0,"missing archive checkpoint")
    }
}

type summary struct { bsp,ap,switches int }

// The exact line order excludes gaps, double commits, unexpected
// ownership or output after termination. Race ordering is unconstrained.
func check(mode string, lines []string) (summary,bool) {
    var r summary
    take:=func(want string) bool {
        if len(lines)==0 || lines[0]!=want {return false}
        lines=lines[1:]
        return true
    }
    if !take("repeat "+mode+" 0 1") || !take("seed "+fields(777)) || !take("seed "+fields(1554)) {
        return r,false
    }
    last:=-1
    denied:=2 // both post-stop attempts, always
    for g:=0;g<100;g++ {
        t:=1554+24*(g+1)+min(49,g+1)
        id:=0
        if !take(fmt.Sprintf("slice %d 0 %s",g,fields(t))) {
            if !take(fmt.Sprintf("slice %d 1 %s",g,fields(t))) { return r,false }
            id=1
        }
        switch mode {
        case "alternate":
            if id!=1-g%2 {return r,false}
        case "missing":
            if id!=0 {return r,false}
        case "delayed":
            if id!=g%2 {return r,false}
            if g%2==0 {
                if !take(fmt.Sprintf("late %d %d",g,g+1)) {return r,false}
                denied++
                if g>0 {denied++}
            }
        case "race":
        default:
            return r,false
        }
        if id==0 { r.bsp++ } else { r.ap++ }
        if last>=0 && id!=last {r.switches++}
        last=id
    }
    return r,take(fmt.Sprintf("pass %d %d %d %s",r.bsp,r.ap,denied,fields(4003))) && len(lines)==0
}

func main() {
    require(len(os.Args)==2,"supply the trace directory")
    checkSeeds()
    fmt.Println("9 archived execution states checked")
    for _,mode:=range []string{"alternate","missing","delayed","race"} {
        raw:=string(load(filepath.Join(os.Args[1],mode+".log")))
        require(strings.HasSuffix(raw,"\n"),"truncated log")
        lines:=strings.Split(strings.TrimSuffix(raw,"\n"),"\n")
        r,ok:=check(mode,lines)
        require(ok,"rejected "+mode)
        bad:=0
        for i,line:= range lines {
            // Delete, duplicate, or alter one record. Each edited trace
            // must be rejected independently by the same checker.
            last:="0"
            if strings.HasSuffix(line,"0") {last="1"}
            for _,change:=range [][]string{nil,{line,line},{line[:len(line)-1]+last}} {
                copyLines:=append([]string{},lines[:i]...)
                copyLines=append(copyLines,change...)
                copyLines=append(copyLines,lines[i+1:]...)
                _,ok:=check(mode,copyLines)
                require(!ok,"accepted altered "+mode)
                bad++
            }
        }
        fmt.Printf("%s: cpu0=%d cpu1=%d switches=%d alterations_rejected=%d\n",mode,r.bsp,r.ap,r.switches,bad)
    }
}
