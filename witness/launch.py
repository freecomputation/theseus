"""Start one disposable VM on a private serial link."""
import os
import subprocess


def start(stack, root, endpoint, name, args, control=None):
    fd = endpoint.fileno()
    base = [os.environ.get("QEMU","qemu-system-x86_64"),"-accel","tcg","-cpu","max",
            "-display","none","-nic","none","-monitor","none",
            "-serial","stdio","-chardev",f"socket,id=line,fd={fd}","-serial","chardev:line"]
    log = stack.enter_context((root/name).open("wb"))
    fds = [fd]
    if control is not None:
        fds.append(control.fileno())
        base += ["-chardev",f"socket,id=qmp,fd={fds[-1]}","-mon","chardev=qmp,mode=control"]
    child = subprocess.Popen(base+args,pass_fds=fds,stdout=log,stderr=subprocess.STDOUT,
                             stdin=subprocess.PIPE if control is not None or name=="client" else subprocess.DEVNULL)
    endpoint.close()
    stack.callback(child.wait)
    stack.callback(child.kill)
    print(name,"qemu pid",child.pid)
    return child
