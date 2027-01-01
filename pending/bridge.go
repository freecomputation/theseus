// A bridge to the pinned, unchanged theseus-csm driver binaries.
// One invocation serves exactly one side of a compact handoff.
package main

import (
    "bytes"
    "encoding/gob"
    "io"
    "os"
    "os/exec"
    "path/filepath"
    "reflect"
    "strconv"
    "syscall"

    "github.com/freecomputation/theseus-csm/block"
)

const (
    sector = block.Sector
    size = 8*sector
    capacity = size + 2*sector
)

func must(err error) {
    if err != nil { panic(err) }
}

func check(ok bool) {
    if !ok { panic("CSM state mismatch") }
}

func binary(version string) string {
    path, err := os.Executable()
    must(err)
    return filepath.Join(filepath.Dir(path), "driver-"+version)
}

func request(op uint32, data []byte) block.Request {
    return block.Request{Op:op, Handle:70+uint64(op), Offset:sector, Length:size, Data:data}
}

func readAt(f *os.File, length uint32) []byte {
    data:=make([]byte, length)
    n,err:=f.ReadAt(data,sector)
    must(err)
    check(n==len(data))
    return data
}

func snapshot(data []byte, done uint32) block.State {
    r:=request(block.Write,data)
    s:=block.State{Schema:1, Capacity:capacity, Pending:&r, Done:done, WrittenBytes:uint64(done)}
    if done==size { s.Completed=1 }
    return s
}

// Reference path, using the stock supervisor and both full requests.
func baseline(f *os.File, cut uint32, data []byte) []byte {
    d,err:=block.Open(f,capacity,binary("v1"))
    must(err)
    defer d.Close()
    swapped:=false
    next:=uint32(sector)
    _,err=d.Do(request(block.Write,data),func(){
        s:=d.Status()
        check(s.Done==next && reflect.DeepEqual(s.State,snapshot(data,next)))
        check(bytes.Equal(readAt(f,next),data[:next]))
        if !swapped && next==cut {
            check(s.Version=="v1" && s.PID>0)
            must(d.Swap(binary("v2"),"v2"))
            t:=d.Status()
            check(t.Version=="v2" && t.PID!=s.PID && reflect.DeepEqual(s.State,t.State))
            check(syscall.Kill(s.PID,0)==syscall.ESRCH)
            swapped=true
        }
        if swapped { next+=2*sector } else { next+=sector }
    })
    must(err)
    check(swapped && next>=size)
    done:=block.State{Schema:1,Capacity:capacity,WrittenBytes:size,Completed:1}
    check(reflect.DeepEqual(d.Status().State,done))
    out,err:=d.Do(request(block.Read,nil),nil)
    must(err)
    done.Completed++
    done.ReadBytes=size
    check(reflect.DeepEqual(d.Status().State,done))
    return out
}

// CSM's private Gob envelopes use exported fields. Keep the version pinned.
type command struct {
    Action string
    Snapshot block.State
    Request block.Request
}
type response struct {
    Version string
    Snapshot block.State
    Err string
}

type client struct {
    version string
    cmd *exec.Cmd
    in io.WriteCloser
    enc *gob.Encoder
    dec *gob.Decoder
}

func launch(f *os.File, version string) *client {
    cmd:=exec.Command(binary(version))
    cmd.ExtraFiles=[]*os.File{f}
    cmd.Stderr=os.Stderr
    in,err:=cmd.StdinPipe()
    must(err)
    out,err:=cmd.StdoutPipe()
    must(err)
    must(cmd.Start())
    return &client{version,cmd,in,gob.NewEncoder(in),gob.NewDecoder(out)}
}

func (c *client) close() {
    must(c.in.Close())
    must(c.cmd.Wait())
    check(c.cmd.ProcessState.Success())
}

func (c *client) call(msg command, want block.State) block.State {
    must(c.enc.Encode(msg))
    var got response
    must(c.dec.Decode(&got))
    check(got.Version==c.version && got.Err=="" && reflect.DeepEqual(got.Snapshot,want))
    return got.Snapshot
}

func (c *client) restore(s block.State) {
    c.call(command{Action:"import",Snapshot:s},s)
    c.call(command{Action:"export"},s)
}

// The v1 process exits and is reaped before this function returns.
func prepare(f *os.File, cut uint32, data []byte) []byte {
    c:=launch(f,"v1")
    defer c.close()
    c.restore(block.State{Schema:1,Capacity:capacity})
    c.call(command{Action:"begin",Request:request(block.Write,data)},snapshot(data,0))
    for n:=uint32(sector); n<=cut; n+=sector {
        c.call(command{Action:"step"},snapshot(data,n))
    }
    s:=c.call(command{Action:"export"},snapshot(data,cut))
    return bytes.Clone(s.Pending.Data[s.Done:])
}

// Fresh process. The only request payload from the old process is suffix.
// Rebuild the full Data field locally to meet the unmodified CSM schema.
func resume(f *os.File, cut uint32, suffix []byte) []byte {
    data:=append(readAt(f,cut),suffix...)
    c:=launch(f,"v2")
    defer c.close()
    c.restore(snapshot(data,cut))
    for n:=cut; n<size; {
        n=min(n+2*sector,uint32(size))
        c.call(command{Action:"step"},snapshot(data,n))
        check(bytes.Equal(readAt(f,n),data[:n]))
    }
    s:=block.State{Schema:1,Capacity:capacity,WrittenBytes:size,Completed:1}
    c.call(command{Action:"export"},s)
    r:=request(block.Read,nil)
    s.Pending=&r
    c.call(command{Action:"begin",Request:r},s)
    var out []byte
    for n:=uint32(2*sector); n<=size; n+=2*sector {
        r.Data=data[:n]
        s.Done=n
        s.ReadBytes=uint64(n)
        if n==size { s.Completed++ }
        got:=c.call(command{Action:"step"},s)
        out=got.Pending.Data
    }
    s.Pending=nil
    s.Done=0
    c.call(command{Action:"export"},s)
    return out
}

func main(){
    check(len(os.Args)==4)
    mode:=os.Args[1]
    n,err:=strconv.ParseUint(os.Args[2],10,32)
    must(err)
    cut:=uint32(n)
    check(cut>0 && cut<size && cut%sector==0)
    length:=size
    if mode=="resume" { length-=int(cut) }
    data,err:=io.ReadAll(io.LimitReader(os.Stdin,int64(length)+1))
    must(err)
    if len(data)!=length { os.Exit(64) }

    f,err:=os.OpenFile(os.Args[3],os.O_RDWR,0)
    must(err)
    defer f.Close()
    var result []byte
    switch mode {
    case "baseline": result=baseline(f,cut,data)
    case "prepare": result=prepare(f,cut,data)
    case "resume": result=resume(f,cut,data)
    default: panic("unknown mode")
    }
    count,err:=os.Stdout.Write(result)
    must(err)
    check(count==len(result))
}
